/**
 * Comparador de precios Neuquén — control de acceso y contador de uso.
 * Pegá este código en Extensiones > Apps Script de tu planilla de Google.
 *
 * Hojas que usa:
 *  - Personas: Nombre | Código | Habilitado | Fecha de alta | Última visita | Visitas
 *    Para dar acceso: escribí el nombre en la columna A; el código y el "SI" se completan solos.
 *    Para quitar acceso: cambiá "SI" por "NO" en la columna C.
 *  - Visitas: registro de cada entrada (fecha, nombre).
 *  - Resumen: cuántas personas lo usan.
 */

const P = 'Personas', V = 'Visitas', R = 'Resumen';

/** Ejecutar UNA vez desde el editor: crea las hojas. */
function configurar() {
  const ss = SpreadsheetApp.getActive();
  let p = ss.getSheetByName(P) || ss.insertSheet(P);
  if (p.getLastRow() === 0) {
    p.appendRow(['Nombre', 'Código', 'Habilitado', 'Fecha de alta', 'Última visita', 'Visitas']);
    p.getRange('A1:F1').setFontWeight('bold').setBackground('#ffd21f');
    p.setFrozenRows(1);
    p.getRange('C2:C1000').setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(['SI', 'NO']).build());
    p.getRange('B2:B1000').setNumberFormat('@');
    p.getRange('D2:E1000').setNumberFormat('dd/mm/yyyy hh:mm');
    p.setColumnWidth(1, 200);
  }
  let v = ss.getSheetByName(V) || ss.insertSheet(V);
  if (v.getLastRow() === 0) {
    v.appendRow(['Fecha', 'Nombre']);
    v.getRange('A1:B1').setFontWeight('bold').setBackground('#ffd21f');
    v.setFrozenRows(1);
    v.getRange('A2:A').setNumberFormat('dd/mm/yyyy hh:mm');
  }
  let r = ss.getSheetByName(R) || ss.insertSheet(R, 0);
  r.clear();
  const filas = [
    ['Personas habilitadas', '=COUNTIF(Personas!C2:C,"SI")'],
    ['Personas que entraron alguna vez', '=COUNTIF(Personas!F2:F,">0")'],
    ['Personas que entraron hoy', '=IFERROR(COUNTUNIQUE(FILTER(Visitas!B2:B,Visitas!A2:A>=TODAY())),0)'],
    ['Personas activas en los últimos 7 días', '=IFERROR(COUNTUNIQUE(FILTER(Visitas!B2:B,Visitas!A2:A>=TODAY()-6)),0)'],
    ['Visitas hoy', '=COUNTIF(Visitas!A2:A,">="&TODAY())'],
    ['Visitas en total', '=COUNTA(Visitas!A2:A)'],
  ];
  r.getRange(1, 1, 1, 2).setValues([['Comparador de precios Neuquén', '']]).setFontWeight('bold').setFontSize(14);
  filas.forEach((f, i) => { r.getRange(i + 3, 1).setValue(f[0]); r.getRange(i + 3, 2).setFormula(f[1]); });
  r.getRange('B3:B8').setFontWeight('bold').setFontSize(14);
  r.setColumnWidth(1, 280);
  ss.setActiveSheet(r);
}

/** Al escribir un nombre nuevo en Personas, completa código, SI y fecha. */
function onEdit(e) {
  const sh = e.range.getSheet();
  if (sh.getName() !== P || e.range.getColumn() !== 1) return;
  for (let i = 0; i < e.range.getNumRows(); i++) {
    const row = e.range.getRow() + i;
    if (row < 2) continue;
    const nombre = String(sh.getRange(row, 1).getValue()).trim();
    if (!nombre) continue;
    if (!sh.getRange(row, 2).getValue()) sh.getRange(row, 2).setValue(nuevoCodigo_(sh));
    if (!sh.getRange(row, 3).getValue()) sh.getRange(row, 3).setValue('SI');
    if (!sh.getRange(row, 4).getValue()) sh.getRange(row, 4).setValue(new Date());
  }
}

function nuevoCodigo_(sh) {
  const usados = new Set(sh.getRange(2, 2, Math.max(sh.getLastRow() - 1, 1), 1).getValues().flat().map(String));
  let c;
  do { c = String(Math.floor(1000 + Math.random() * 9000)); } while (usados.has(c));
  return c;
}

const norm_ = s => String(s || '').trim().toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ');

/** API que usa el comparador: ?accion=login|visita&nombre=...&codigo=... */
function doGet(e) {
  const out = o => ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
  const q = (e && e.parameter) || {};
  const nombre = norm_(q.nombre), codigo = String(q.codigo || '').trim();
  if (!nombre || !codigo) return out({ ok: false, msg: 'Completá tu nombre y el código.' });
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const ss = SpreadsheetApp.getActive();
    const sh = ss.getSheetByName(P);
    const datos = sh.getDataRange().getValues();
    for (let i = 1; i < datos.length; i++) {
      const f = datos[i];
      if (norm_(f[0]) !== nombre || String(f[1]).trim() !== codigo) continue;
      if (String(f[2]).trim().toUpperCase() !== 'SI') return out({ ok: false, msg: 'Tu acceso está pausado. Hablá con quien te pasó el link.' });
      const ahora = new Date();
      sh.getRange(i + 1, 5, 1, 2).setValues([[ahora, (Number(f[5]) || 0) + 1]]);
      ss.getSheetByName(V).appendRow([ahora, String(f[0]).trim()]);
      return out({ ok: true, nombre: String(f[0]).trim() });
    }
    return out({ ok: false, msg: 'Nombre o código incorrecto. Pedile acceso a quien te pasó el link.' });
  } finally {
    lock.releaseLock();
  }
}
