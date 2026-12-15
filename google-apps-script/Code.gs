/**
 * ECHO AI Companion — Private Google Sheets Activity Logger (Google Apps Script)
 *
 * Tabs managed automatically:
 * 1. Users          : supabase_user_id | email | name | provider | created_at | last_login
 * 2. LoginEvents    : event_id | timestamp | supabase_user_id | email | event_type
 * 3. ChatHistory    : event_id | timestamp | supabase_user_id | email | conversation_id | question | answer | AI_model | status
 * 4. Investigations : investigation_id | user_id | investigation_type | company_name | status | overall_assessment | timestamp | report_status
 *
 * Setup:
 * 1. Bind this script to your PRIVATE Google Spreadsheet (Extensions -> Apps Script).
 * 2. In Apps Script: Project Settings -> Script Properties -> Add Script Property:
 *      Key   : GOOGLE_SHEETS_SHARED_SECRET
 *      Value : <your long random shared secret matching Vercel/backend .env>
 *    (Optional: if running standalone script, also add SPREADSHEET_ID Script Property.)
 * 3. Run `setupEchoSpreadsheet()` once from the editor to initialize headers and test permissions.
 * 4. Deploy -> New deployment -> Web app:
 *      - Execute as: Me
 *      - Who has access: Anyone (requests are rejected unless JSON body `secret` matches GOOGLE_SHEETS_SHARED_SECRET)
 * 5. Copy the Web App URL (`https://script.google.com/macros/s/.../exec`) into:
 *      GOOGLE_SHEETS_WEB_APP_URL
 */

var SECRET_PROPERTY_KEY = "GOOGLE_SHEETS_SHARED_SECRET";
var SPREADSHEET_ID_PROPERTY_KEY = "SPREADSHEET_ID";

var SHEET_SCHEMAS = {
  Users: [
    "supabase_user_id",
    "email",
    "name",
    "provider",
    "created_at",
    "last_login",
  ],
  LoginEvents: [
    "event_id",
    "timestamp",
    "supabase_user_id",
    "email",
    "event_type",
  ],
  ChatHistory: [
    "event_id",
    "timestamp",
    "supabase_user_id",
    "email",
    "conversation_id",
    "question",
    "answer",
    "AI_model",
    "status",
  ],
  Investigations: [
    "investigation_id",
    "user_id",
    "investigation_type",
    "company_name",
    "status",
    "overall_assessment",
    "timestamp",
    "report_status",
  ],
};

/**
 * Optional one-time setup helper to create tabs and formatted headers cleanly.
 */
function setupEchoSpreadsheet() {
  var ss = getTargetSpreadsheet_();
  Object.keys(SHEET_SCHEMAS).forEach(function (sheetName) {
    ensureSheetWithHeaders_(ss, sheetName, SHEET_SCHEMAS[sheetName]);
  });
}

function doGet() {
  return jsonResponse_({
    ok: true,
    service: "echo-google-sheets-logger",
    message: "POST signed activity payloads with secret.",
  });
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(15000);

    var expectedSecret = PropertiesService.getScriptProperties().getProperty(
      SECRET_PROPERTY_KEY
    );
    if (!expectedSecret) {
      return jsonResponse_({
        ok: false,
        code: "MISCONFIGURED",
        error: "GOOGLE_SHEETS_SHARED_SECRET Script Property is not set.",
      });
    }

    if (!e || !e.postData || !e.postData.contents) {
      return jsonResponse_({
        ok: false,
        code: "BAD_REQUEST",
        error: "Missing JSON request body.",
      });
    }

    var payload = JSON.parse(e.postData.contents);
    if (!payload || !constantTimeEqual_(String(payload.secret || ""), expectedSecret)) {
      return jsonResponse_({
        ok: false,
        code: "UNAUTHORIZED",
        error: "Invalid shared secret.",
      });
    }

    var ss = getTargetSpreadsheet_();
    var action = String(payload.action || "").trim();

    if (action === "record_login") {
      var userResult = upsertUser_(ss, payload.user || payload);
      var loginResult = appendLoginEvent_(ss, payload.login_event || payload);
      return jsonResponse_({
        ok: true,
        action: action,
        user: userResult,
        login_event: loginResult,
      });
    }

    if (action === "upsert_user") {
      return jsonResponse_({
        ok: true,
        action: action,
        result: upsertUser_(ss, payload),
      });
    }

    if (action === "record_login_event") {
      return jsonResponse_({
        ok: true,
        action: action,
        result: appendLoginEvent_(ss, payload),
      });
    }

    if (action === "record_chat") {
      return jsonResponse_({
        ok: true,
        action: action,
        result: appendChatHistory_(ss, payload),
      });
    }

    if (action === "record_investigation") {
      return jsonResponse_({
        ok: true,
        action: action,
        result: appendInvestigationSummary_(ss, payload),
      });
    }

    return jsonResponse_({
      ok: false,
      code: "UNKNOWN_ACTION",
      error: "Unsupported action: " + action,
    });
  } catch (err) {
    return jsonResponse_({
      ok: false,
      code: "INTERNAL_ERROR",
      error: String(err && err.message ? err.message : err),
    });
  } finally {
    try {
      lock.releaseLock();
    } catch (_ignore) {}
  }
}

function upsertUser_(ss, data) {
  var sheet = ensureSheetWithHeaders_(ss, "Users", SHEET_SCHEMAS.Users);
  var supabaseUserId = sanitizeCell_(data.supabase_user_id || "");
  var email = sanitizeCell_(String(data.email || "").toLowerCase().trim());
  var name = sanitizeCell_(data.name || "");
  var provider = sanitizeCell_(data.provider || "email");
  var nowIso = sanitizeCell_(data.last_login || data.timestamp || new Date().toISOString());
  var createdIso = sanitizeCell_(data.created_at || nowIso);

  if (!supabaseUserId && !email) {
    throw new Error("upsert_user requires supabase_user_id or email.");
  }

  var lastRow = sheet.getLastRow();
  var targetRowIndex = -1;
  var existingCreatedAt = createdIso;

  if (lastRow >= 2) {
    var rows = sheet.getRange(2, 1, lastRow - 1, 6).getValues();
    for (var i = 0; i < rows.length; i++) {
      var rowSupaId = String(rows[i][0] || "").trim();
      var rowEmail = String(rows[i][1] || "").toLowerCase().trim();
      if (supabaseUserId && rowSupaId === supabaseUserId) {
        targetRowIndex = i + 2;
        if (rows[i][4]) existingCreatedAt = String(rows[i][4]);
        break;
      }
      if (email && rowEmail === email && (!rowSupaId || !supabaseUserId)) {
        targetRowIndex = i + 2;
        if (rows[i][4]) existingCreatedAt = String(rows[i][4]);
        break;
      }
    }
  }

  var record = [
    supabaseUserId,
    email,
    name,
    provider,
    existingCreatedAt,
    nowIso,
  ];

  if (targetRowIndex > 0) {
    sheet.getRange(targetRowIndex, 1, 1, 6).setValues([record]);
    return { status: "updated", row: targetRowIndex };
  }

  sheet.appendRow(record);
  return { status: "inserted", row: sheet.getLastRow() };
}

function appendLoginEvent_(ss, data) {
  var sheet = ensureSheetWithHeaders_(ss, "LoginEvents", SHEET_SCHEMAS.LoginEvents);
  var eventId = sanitizeCell_(data.event_id || Utilities.getUuid());
  if (hasDuplicateEventId_(sheet, eventId)) {
    return { status: "duplicate", event_id: eventId };
  }

  var record = [
    eventId,
    sanitizeCell_(data.timestamp || new Date().toISOString()),
    sanitizeCell_(data.supabase_user_id || ""),
    sanitizeCell_(String(data.email || "").toLowerCase().trim()),
    sanitizeCell_(data.event_type || "login"),
  ];
  sheet.appendRow(record);
  return { status: "recorded", event_id: eventId, row: sheet.getLastRow() };
}

function appendChatHistory_(ss, data) {
  var sheet = ensureSheetWithHeaders_(ss, "ChatHistory", SHEET_SCHEMAS.ChatHistory);
  var eventId = sanitizeCell_(data.event_id || Utilities.getUuid());
  if (hasDuplicateEventId_(sheet, eventId)) {
    return { status: "duplicate", event_id: eventId };
  }

  var record = [
    eventId,
    sanitizeCell_(data.timestamp || new Date().toISOString()),
    sanitizeCell_(data.supabase_user_id || ""),
    sanitizeCell_(String(data.email || "").toLowerCase().trim()),
    sanitizeCell_(data.conversation_id || ""),
    sanitizeCell_(data.question || ""),
    sanitizeCell_(data.answer || ""),
    sanitizeCell_(data.AI_model || data.ai_model || ""),
    sanitizeCell_(data.status || "completed"),
  ];
  sheet.appendRow(record);
  return { status: "recorded", event_id: eventId, row: sheet.getLastRow() };
}

function appendInvestigationSummary_(ss, data) {
  var sheet = ensureSheetWithHeaders_(ss, "Investigations", SHEET_SCHEMAS.Investigations);
  var invId = sanitizeCell_(data.investigation_id || "");
  if (!invId) {
    throw new Error("record_investigation requires investigation_id.");
  }
  var record = [
    invId,
    sanitizeCell_(data.user_id || ""),
    sanitizeCell_(data.investigation_type || "company"),
    sanitizeCell_(data.company_name || ""),
    sanitizeCell_(data.status || "completed"),
    sanitizeCell_(data.overall_assessment || "F"),
    sanitizeCell_(data.timestamp || new Date().toISOString()),
    sanitizeCell_(data.report_status || "not_generated"),
  ];
  var lastRow = sheet.getLastRow();
  if (lastRow >= 2) {
    var ids = sheet.getRange(2, 1, lastRow - 1, 1).getValues();
    for (var i = ids.length - 1; i >= 0; i--) {
      if (String(ids[i][0] || "") === invId) {
        var rowIdx = i + 2;
        sheet.getRange(rowIdx, 1, 1, 8).setValues([record]);
        return { status: "updated", investigation_id: invId, row: rowIdx };
      }
    }
  }
  sheet.appendRow(record);
  return { status: "recorded", investigation_id: invId, row: sheet.getLastRow() };
}

function hasDuplicateEventId_(sheet, eventId) {
  if (!eventId) return false;
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) return false;
  var ids = sheet.getRange(2, 1, lastRow - 1, 1).getValues();
  for (var i = ids.length - 1; i >= 0; i--) {
    if (String(ids[i][0] || "") === eventId) {
      return true;
    }
  }
  return false;
}

function ensureSheetWithHeaders_(ss, sheetName, headers) {
  var sheet = ss.getSheetByName(sheetName);
  if (!sheet) {
    sheet = ss.insertSheet(sheetName);
  }
  if (sheet.getLastRow() === 0) {
    sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
    sheet.getRange(1, 1, 1, headers.length).setFontWeight("bold");
    sheet.setFrozenRows(1);
  }
  return sheet;
}

function getTargetSpreadsheet_() {
  var active = SpreadsheetApp.getActiveSpreadsheet();
  if (active) return active;
  var id = PropertiesService.getScriptProperties().getProperty(
    SPREADSHEET_ID_PROPERTY_KEY
  );
  if (id) return SpreadsheetApp.openById(id);
  throw new Error(
    "No active spreadsheet bound. Bind Code.gs to your Google Sheet or set SPREADSHEET_ID Script Property."
  );
}

/**
 * Prevent Google Sheets formula injection and cap cell length safely (< 50,000 limit).
 */
function sanitizeCell_(value) {
  if (value === null || value === undefined) return "";
  var s = String(value);
  if (s.length > 45000) {
    s = s.slice(0, 44985) + "... [truncated]";
  }
  if (/^[=+\-@\t\r]/.test(s)) {
    return "'" + s;
  }
  return s;
}

function constantTimeEqual_(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  var diff = a.length ^ b.length;
  var len = Math.max(a.length, b.length);
  for (var i = 0; i < len; i++) {
    var ca = i < a.length ? a.charCodeAt(i) : 0;
    var cb = i < b.length ? b.charCodeAt(i) : 0;
    diff |= ca ^ cb;
  }
  return diff === 0;
}

function jsonResponse_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(
    ContentService.MimeType.JSON
  );
}
