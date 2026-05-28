/**
 * Google Apps Script для бота маникюра
 * ==============================================
 * УСТАНОВКА / ОБНОВЛЕНИЕ:
 * 1. Расширения → Apps Script → вставьте этот код → Сохранить
 * 2. Развернуть → Управление развёртываниями
 *    → карандаш ✏️ → Версия: Новая версия → Сохранить
 *
 * Чтобы переоформить всю таблицу — запустите styleTable()
 * ==============================================
 *
 * Колонки: A=ID  B=Имя  C=Телефон  D=Telegram  E=Дата  F=Время
 *          G=Мастер  H=Услуга  I=Цена  J=Статус  K=Создана
 */

var HEADERS    = ["ID","Имя","Телефон","Telegram","Дата","Время","Мастер","Услуга","Цена","Статус","Создана"];
var COL_WIDTHS = [50, 160, 130, 120, 145, 75, 130, 165, 90, 145, 145];

var C_HEADER_BG   = "#2c1654";
var C_HEADER_TEXT = "#ffffff";
var C_ROW_EVEN    = "#fdf2f8";
var C_ROW_ODD     = "#ffffff";
var C_BORDER      = "#e8d5f0";

function getSheet() {
  return SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
}


// ── Стиль заголовка ───────────────────────────────────────────────────────────

function applyHeaderStyle() {
  var sheet = getSheet();
  var r = sheet.getRange(1, 1, 1, HEADERS.length);
  r.setValues([HEADERS]);
  r.setBackground(C_HEADER_BG);
  r.setFontColor(C_HEADER_TEXT);
  r.setFontWeight("bold");
  r.setFontSize(10);
  r.setHorizontalAlignment("center");
  r.setVerticalAlignment("middle");
  r.setBorder(true, true, true, true, true, true, C_HEADER_BG, SpreadsheetApp.BorderStyle.SOLID);
  sheet.setRowHeight(1, 36);
  sheet.setFrozenRows(1);
  for (var i = 0; i < COL_WIDTHS.length; i++) {
    sheet.setColumnWidth(i + 1, COL_WIDTHS[i]);
  }
  // Телефон и Telegram — текстовый формат, иначе Sheets отбрасывает "+"
  sheet.getRange(2, 3, sheet.getMaxRows() - 1, 1).setNumberFormat("@");
  sheet.getRange(2, 4, sheet.getMaxRows() - 1, 1).setNumberFormat("@");
}


// ── Стиль одной строки данных ─────────────────────────────────────────────────

function applyRowStyle(sheet, row) {
  var bg = (row % 2 === 0) ? C_ROW_EVEN : C_ROW_ODD;
  var r  = sheet.getRange(row, 1, 1, HEADERS.length);
  r.setBackground(bg);
  r.setFontSize(10);
  r.setVerticalAlignment("middle");
  r.setHorizontalAlignment("left");
  r.setBorder(false, false, true, false, false, false, C_BORDER, SpreadsheetApp.BorderStyle.SOLID);
  sheet.setRowHeight(row, 28);
  [1, 6, 9, 10, 11].forEach(function(col) {
    sheet.getRange(row, col).setHorizontalAlignment("center");
  });
  // Телефон (C) и Telegram (D) — текст, чтобы сохранялся "+"
  sheet.getRange(row, 3).setNumberFormat("@");
  sheet.getRange(row, 4).setNumberFormat("@");
}


// ── Полное переоформление (запускать вручную) ─────────────────────────────────

function styleTable() {
  var sheet = getSheet();
  applyHeaderStyle();
  var last = sheet.getLastRow();
  for (var r = 2; r <= last; r++) {
    applyRowStyle(sheet, r);
  }
}


// ── doPost ────────────────────────────────────────────────────────────────────

function doPost(e) {
  try {
    var data  = JSON.parse(e.postData.contents);
    var sheet = getSheet();

    // Авто-исправление заголовков
    var g1 = sheet.getLastRow() > 0 ? sheet.getRange(1, 7).getValue() : "";
    if (sheet.getLastRow() === 0 || g1 !== "Мастер") {
      applyHeaderStyle();
    }

    if (data.action === "append") {
      sheet.appendRow([
        data.id         || "",
        data.name       || "",
        data.phone      || "",
        data.telegram   || "",
        data.date       || "",
        data.time       || "",
        data.master     || "",
        data.service    || "",
        data.price      || "",
        data.status     || "",
        data.created_at || new Date().toLocaleString("ru-RU"),
      ]);
      var newRow = sheet.getLastRow();
      applyRowStyle(sheet, newRow);
      return ok({ row: newRow });
    }

    if (data.action === "update_status") {
      var row = parseInt(data.row);
      if (row > 1 && row <= sheet.getLastRow()) {
        sheet.getRange(row, 10).setValue(data.status || "");
      }
      return ok({});
    }

    if (data.action === "test") {
      return ok({ message: "connection ok", rows: sheet.getLastRow() });
    }

    return err("unknown action: " + data.action);

  } catch (ex) {
    return err(ex.toString());
  }
}


// ── doGet ─────────────────────────────────────────────────────────────────────

function doGet(e) {
  return ContentService
    .createTextOutput(JSON.stringify({ status: "ok", message: "manicure bot sheets" }))
    .setMimeType(ContentService.MimeType.JSON);
}

function ok(extra) {
  return ContentService
    .createTextOutput(JSON.stringify(Object.assign({ status: "ok" }, extra)))
    .setMimeType(ContentService.MimeType.JSON);
}

function err(msg) {
  return ContentService
    .createTextOutput(JSON.stringify({ status: "error", message: msg }))
    .setMimeType(ContentService.MimeType.JSON);
}
