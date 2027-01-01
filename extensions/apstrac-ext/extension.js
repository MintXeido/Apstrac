"use strict";

const { execFile } = require("child_process");
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");

const TOKEN_TYPES = ["string", "number", "boolean", "property", "type"];
const LEGEND = new vscode.SemanticTokensLegend(TOKEN_TYPES, []);

const BOOL_RE = /^(?:true|false|yes|no|y|n|t|f|1|0)$/i;
const NUM_RE = /^-?\d+(?:\.\d+)?$/;
const UINT_RE = /^\d+$/;
const HEX_RE = /^(?:0[xX]|#)?[0-9a-fA-F]+$/;
const BOOL_WORDS_RE = /^(?:true|false|yes|no|y|n|t|f)$/i;
const SCALAR_TYPES = new Set(["any", "str", "int", "boo", "flo", "dob", "chr", "uni", "emp", "hex"]);
const KNOWN_TYPES = new Set(["any", "str", "int", "boo", "rec", "arr", "box", "roo", "flo", "dob", "chr", "uni", "emp", "hex"]);
const HEADER_KEYWORDS = new Set(["file", "use", "link", "set", "dat", "ini", "dec", "enc"]);
const SKIP_DIRS = new Set(["node_modules", ".git", "__pycache__", ".venv", "venv"]);

// Workspace-wide cache of discovered .msh custom stypes and datatypes.
const schemeCache = {
  stypes: new Map(),    // name -> { name, emit, partition: string[] }
  datatypes: new Map(), // name -> { name, host, stypes: string[], fields: [{ name, type, bounds: [lo, hi] | null }] }
};

function unquote(val) {
  if (!val || val.length < 2) return val;
  const first = val[0];
  const last = val[val.length - 1];
  if ((first === '"' || first === "'") && last === first) {
    return val.slice(1, -1);
  }
  return val;
}

/**
 * Lexer returning flat tokens with VS Code (line, col, len) positions and
 * any lexical errors (e.g., unterminated quotes).
 */
function lexDocument(text) {
  const tokens = [];
  const errors = [];
  let i = 0;
  let line = 0;
  let col = 0;
  const len = text.length;

  const advance = (ch) => {
    if (ch === "\n") {
      line += 1;
      col = 0;
    } else {
      col += 1;
    }
  };

  while (i < len) {
    const ch = text[i];
    if (ch === " " || ch === "\t" || ch === "\r" || ch === "\n") {
      advance(ch);
      i += 1;
      continue;
    }
    if (ch === "/" && i + 1 < len && text[i + 1] === "/") {
      while (i < len && text[i] !== "\n") {
        advance(text[i]);
        i += 1;
      }
      continue;
    }
    const startLine = line;
    const startCol = col;
    if (ch === '"' || ch === "'") {
      const quote = ch;
      const strStart = i;
      advance(ch);
      i += 1;
      let closed = false;
      while (i < len) {
        const cur = text[i];
        if (cur === "\\" && i + 1 < len) {
          advance(cur);
          i += 1;
          advance(text[i]);
          i += 1;
          continue;
        }
        advance(cur);
        i += 1;
        if (cur === quote) {
          closed = true;
          break;
        }
      }
      if (!closed) {
        errors.push({
          line: startLine,
          col: startCol,
          len: 1,
          message: `Unterminated ${quote === '"' ? "double" : "single"}-quoted string.`,
        });
      }
      const rawStr = text.slice(strStart, i);
      tokens.push({ value: unquote(rawStr), line: startLine, col: startCol, len: rawStr.length, quoted: true, skip: true });
      continue;
    }
    if (",:;{}[]".includes(ch)) {
      tokens.push({ value: ch, line: startLine, col: startCol, len: 1, quoted: false });
      advance(ch);
      i += 1;
      continue;
    }
    const start = i;
    while (i < len) {
      const cur = text[i];
      if (",:;{}[]\"'".includes(cur)) break;
      if (cur === "/" && i + 1 < len && text[i + 1] === "/") break;
      if (cur === "\n") break;
      advance(cur);
      i += 1;
    }
    const raw = text.slice(start, i);
    const trimmed = raw.trimEnd();
    if (trimmed.length > 0) {
      tokens.push({
        value: trimmed,
        line: startLine,
        col: startCol,
        len: trimmed.length,
        quoted: false,
      });
    }
  }
  return { tokens, errors };
}

/**
 * Lightweight recursive reader for v2 .msh set: and dat: blocks.
 */
function parseMshText(text, targetStypes, targetDatatypes) {
  const { tokens } = lexDocument(text);
  let i = 0;

  const peek = () => (i < tokens.length ? tokens[i] : null);
  const take = () => tokens[i++];

  const readSequence = (terminator) => {
    const items = [];
    while (i < tokens.length) {
      const t = peek();
      if (t.value === terminator) {
        take();
        return items;
      }
      if (t.value === "{") {
        take();
        items.push(readSequence("}"));
      } else if (t.value === ",") {
        take();
      } else {
        items.push(take());
      }
    }
    return items;
  };

  const toPairs = (arr) => {
    const map = {};
    for (let j = 0; j + 1 < arr.length; j += 2) {
      const k = arr[j];
      const v = arr[j + 1];
      if (k && !Array.isArray(k)) {
        map[k.value] = v;
      }
    }
    return map;
  };

  while (i < tokens.length) {
    const sec = take();
    if (sec.value !== "set" && sec.value !== "dat") {
      if (peek() && peek().value === ":") {
        take();
        readSequence(";");
      }
      continue;
    }
    if (!peek() || peek().value !== ":") continue;
    take();
    const decls = readSequence(";");

    if (sec.value === "set") {
      for (let j = 0; j + 1 < decls.length; j += 2) {
        const nameTok = decls[j];
        const body = decls[j + 1];
        if (!nameTok || Array.isArray(nameTok) || !Array.isArray(body)) continue;
        const props = toPairs(body);
        const emitVal = props.emit && !Array.isArray(props.emit) ? props.emit.value : null;
        const partRaw = props.partition;
        const partition = [];
        if (Array.isArray(partRaw)) {
          for (const p of partRaw) {
            if (p && !Array.isArray(p)) partition.push(p.value.replace(/^&/, ""));
          }
        } else if (partRaw && !Array.isArray(partRaw)) {
          partition.push(partRaw.value.replace(/^&/, ""));
        }
        targetStypes.set(nameTok.value, { name: nameTok.value, emit: emitVal, partition });
      }
    } else if (sec.value === "dat") {
      // Only handle v2 named-map dat declarations: name, { ... }
      for (let j = 0; j + 1 < decls.length; j += 2) {
        const nameTok = decls[j];
        const body = decls[j + 1];
        if (!nameTok || Array.isArray(nameTok) || !Array.isArray(body)) continue;
        const props = toPairs(body);
        const host = props.host && !Array.isArray(props.host) ? props.host.value : "object";
        const stypes = [];
        if (Array.isArray(props.stypes)) {
          for (const s of props.stypes) {
            if (s && !Array.isArray(s)) stypes.push(s.value.replace(/^&/, ""));
          }
        }
        const fields = [];
        if (Array.isArray(props.fields)) {
          for (let k = 0; k + 1 < props.fields.length; k += 2) {
            const fTok = props.fields[k];
            const fBody = props.fields[k + 1];
            if (!fTok || Array.isArray(fTok) || !Array.isArray(fBody)) continue;
            const fProps = toPairs(fBody);
            const fType = fProps.type && !Array.isArray(fProps.type) ? fProps.type.value : "any";
            let bounds = null;
            if (fProps.bounds && !Array.isArray(fProps.bounds)) {
              const parts = fProps.bounds.value.split("|");
              if (parts.length === 2) {
                const lo = parseInt(parts[0], 10);
                const hi = parseInt(parts[1], 10);
                if (!Number.isNaN(lo) && !Number.isNaN(hi)) bounds = [lo, hi];
              }
            }
            fields.push({ name: fTok.value, type: fType, bounds });
          }
        }
        targetDatatypes.set(nameTok.value, { name: nameTok.value, host, stypes, fields });
      }
    }
  }
}

function collectMshFiles(dir, out) {
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries) {
    if (SKIP_DIRS.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      collectMshFiles(full, out);
    } else if (entry.isFile() && entry.name.endsWith(".msh")) {
      out.push(full);
    }
  }
}

function scanWorkspaceSchemes() {
  const nextStypes = new Map();
  const nextDatatypes = new Map();
  const folders = vscode.workspace.workspaceFolders || [];
  const files = [];
  for (const folder of folders) {
    collectMshFiles(folder.uri.fsPath, files);
  }
  // Load common.msh first so custom schemes can reference its stypes.
  files.sort((a, b) => {
    const aCommon = path.basename(a) === "common.msh" ? 0 : 1;
    const bCommon = path.basename(b) === "common.msh" ? 0 : 1;
    return aCommon - bCommon || a.localeCompare(b);
  });
  for (const file of files) {
    try {
      const content = fs.readFileSync(file, "utf-8");
      parseMshText(content, nextStypes, nextDatatypes);
    } catch {
      // Ignore unreadable files during background scan
    }
  }
  schemeCache.stypes = nextStypes;
  schemeCache.datatypes = nextDatatypes;
}

function getEffectiveSchemes(document) {
  const stypes = new Map(schemeCache.stypes);
  const datatypes = new Map(schemeCache.datatypes);
  // Also follow explicit `use: '...';` directives relative to the active document.
  const baseDir = document.uri && document.uri.fsPath ? path.dirname(document.uri.fsPath) : null;
  if (baseDir) {
    const { tokens } = lexDocument(document.getText());
    for (let i = 0; i + 2 < tokens.length; i += 1) {
      if (tokens[i].value === "use" && tokens[i + 1].value === ":") {
        let j = i + 2;
        while (j < tokens.length && tokens[j].value !== ";") {
          const refTok = tokens[j++];
          if (refTok.value === ",") continue;
          const resolved = path.isAbsolute(refTok.value)
            ? refTok.value
            : path.resolve(baseDir, refTok.value);
          if (fs.existsSync(resolved)) {
            try {
              parseMshText(fs.readFileSync(resolved, "utf-8"), stypes, datatypes);
            } catch {
              // ignore parse failure on referenced file
            }
          }
        }
      }
    }
  }
  return { stypes, datatypes };
}

function parsePartitionRules(rawParts) {
  let defaultType = null;
  let sizeCount = 0;
  const rules = [];
  for (const part of rawParts) {
    const item = part.trim();
    if (!item) continue;
    if (!item.includes("~")) {
      if (/^\d+$/.test(item) || /^\d+\|\d+$/.test(item)) {
        sizeCount += 1;
        continue;
      }
      const base = item.includes("[") ? item.slice(0, item.indexOf("[")).trim() : item;
      defaultType = base;
      continue;
    }
    let dir = "start";
    let body = item;
    if (body.startsWith(">>")) {
      dir = "start";
      body = body.slice(2).trim();
    } else if (body.startsWith("<<")) {
      dir = "end";
      body = body.slice(2).trim();
    }
    const tildeIdx = body.indexOf("~");
    const rangePart = body.slice(0, tildeIdx).trim();
    const typePart = body.slice(tildeIdx + 1).trim();
    const baseType = typePart.includes("[") ? typePart.slice(0, typePart.indexOf("[")).trim() : typePart;
    let lo = 0;
    let hi = 0;
    if (rangePart.includes("|")) {
      const [a, b] = rangePart.split("|", 2);
      lo = parseInt(a.trim(), 10);
      hi = parseInt(b.trim(), 10);
    } else {
      lo = hi = parseInt(rangePart, 10);
    }
    if (!Number.isNaN(lo) && !Number.isNaN(hi)) {
      rules.push({ dir, lo, hi, type: baseType });
    }
  }
  return { defaultType, rules, sizeCount };
}

function typeForSlot(spec, index, total) {
  for (const rule of spec.rules) {
    if (rule.dir === "start" && index >= rule.lo && index <= rule.hi) {
      return rule.type;
    }
    if (rule.dir === "end" && total != null) {
      const s = total - 1 - rule.hi;
      const e = total - 1 - rule.lo;
      if (index >= s && index <= e) {
        return rule.type;
      }
    }
  }
  return spec.defaultType;
}

function classifyValue(tok, expectedType) {
  if (tok.skip || tok.quoted) return null;
  if (expectedType === "str") return "string";
  if (expectedType === "int") return NUM_RE.test(tok.value) ? "number" : null;
  if (expectedType === "boo") return BOOL_RE.test(tok.value) ? "boolean" : null;
  if (expectedType === "any") {
    if (BOOL_WORDS_RE.test(tok.value)) return "boolean";
    if (NUM_RE.test(tok.value)) return "number";
    return "string";
  }
  return null;
}

function pushToken(builder, tok, kind) {
  if (!kind || tok.skip || tok.len <= 0) return;
  builder.push(tok.line, tok.col, tok.len, TOKEN_TYPES.indexOf(kind), 0);
}

function makeRange(tok) {
  return new vscode.Range(tok.line, tok.col, tok.line, tok.col + Math.max(tok.len, 1));
}

function validateStructItems(items, dtypeDef, anchorTok, diagnostics) {
  const fields = dtypeDef.fields;
  if (!fields || fields.length === 0) return;
  for (let idx = 0; idx < items.length; idx += 1) {
    const item = items[idx];
    if (idx >= fields.length) {
      diagnostics.push(
        new vscode.Diagnostic(
          makeRange(item),
          `Too many values for '${dtypeDef.name}' (expected ${fields.length}: ${fields.map((f) => f.name).join(", ")}).`,
          vscode.DiagnosticSeverity.Error
        )
      );
      continue;
    }
    const spec = fields[idx];
    if (spec.type === "int") {
      if (item.quoted || item.skip || !NUM_RE.test(item.value)) {
        diagnostics.push(
          new vscode.Diagnostic(
            makeRange(item),
            `Invalid integer value '${item.skip ? "<string>" : item.value}' for field '${spec.name}' of '${dtypeDef.name}'.`,
            vscode.DiagnosticSeverity.Error
          )
        );
      } else if (spec.bounds) {
        const num = Number(item.value);
        const [lo, hi] = spec.bounds;
        if (num < lo || num > hi) {
          diagnostics.push(
            new vscode.Diagnostic(
              makeRange(item),
              `Value ${num} for field '${spec.name}' of '${dtypeDef.name}' is out of bounds [${lo}, ${hi}].`,
              vscode.DiagnosticSeverity.Error
            )
          );
        }
      }
    } else if (spec.type === "boo") {
      if (item.quoted || item.skip || !BOOL_RE.test(item.value)) {
        diagnostics.push(
          new vscode.Diagnostic(
            makeRange(item),
            `Invalid boolean value '${item.skip ? "<string>" : item.value}' for field '${spec.name}' of '${dtypeDef.name}'.`,
            vscode.DiagnosticSeverity.Error
          )
        );
      }
    }
  }
  if (items.length < fields.length) {
    diagnostics.push(
      new vscode.Diagnostic(
        makeRange(anchorTok),
        `Datatype '${dtypeDef.name}' requires ${fields.length} values (${fields.map((f) => f.name).join(", ")}), got ${items.length}.`,
        vscode.DiagnosticSeverity.Error
      )
    );
  }
}

function analyzeDiagnostics(document) {
  const cfg = vscode.workspace.getConfiguration("apstrac.manual", document.uri);
  if (!cfg.get("diagnostics", true)) return [];

  const optLevel = cfg.get("optimizationLevel", "balanced");
  const { tokens, errors } = lexDocument(document.getText());
  const { stypes, datatypes } = getEffectiveSchemes(document);
  const diagnostics = [];

  // 1. Lexical errors (unterminated quotes)
  for (const err of errors) {
    diagnostics.push(
      new vscode.Diagnostic(
        new vscode.Range(err.line, err.col, err.line, err.col + err.len),
        err.message,
        vscode.DiagnosticSeverity.Error
      )
    );
  }

  // 2. Balanced brace & bracket check
  const stack = [];
  const pairs = { "{": "}", "[": "]" };
  const closers = { "}": "{", "]": "[" };
  for (const tok of tokens) {
    if (tok.skip) continue;
    if (pairs[tok.value]) {
      stack.push(tok);
    } else if (closers[tok.value]) {
      const top = stack[stack.length - 1];
      if (!top || top.value !== closers[tok.value]) {
        diagnostics.push(
          new vscode.Diagnostic(
            makeRange(tok),
            `Unexpected closing '${tok.value}'.`,
            vscode.DiagnosticSeverity.Error
          )
        );
      } else {
        stack.pop();
      }
    }
  }
  for (const unclosed of stack) {
    diagnostics.push(
      new vscode.Diagnostic(
        makeRange(unclosed),
        `Unclosed '${unclosed.value}' (expected '${pairs[unclosed.value]}').`,
        vscode.DiagnosticSeverity.Error
      )
    );
  }

  // 3. Structural checks + custom scheme validation + optimization hints
  const isScheme = document.languageId === "manual-msh";
  const isDea = document.languageId === "manual-dea";
  const isSchemeOrDea = isScheme || isDea;
  const docDir = document.uri && document.uri.fsPath ? path.dirname(document.uri.fsPath) : null;
  let allowOverflow = true;
  const seenKeys = new Map(); // key -> first token
  const scalarRuns = [];
  let i = 0;

  while (i < tokens.length) {
    const head = tokens[i++];
    if (head.skip || head.value === ";") continue;

    // Validate top-level section keywords in .msh and .dea
    if (isScheme && !["file", "use", "set", "dat"].includes(head.value)) {
      diagnostics.push(
        new vscode.Diagnostic(
          makeRange(head),
          `Unsupported .msh section '${head.value}'; expected 'file', 'use', 'set', or 'dat'.`,
          vscode.DiagnosticSeverity.Error
        )
      );
    } else if (isDea && !["file", "use", "ini", "dec", "enc"].includes(head.value)) {
      diagnostics.push(
        new vscode.Diagnostic(
          makeRange(head),
          `Unsupported .dea section '${head.value}'; expected 'file', 'use', 'ini', 'dec', or 'enc'.`,
          vscode.DiagnosticSeverity.Error
        )
      );
    }

    // Track `file: overflowing, false;` flag in .sma/.cma
    if (!isSchemeOrDea && head.value === "file" && i < tokens.length && tokens[i].value === ":") {
      let f = i + 1;
      let depth = 0;
      while (f < tokens.length) {
        const ft = tokens[f];
        if (ft.value === ";" && depth === 0) break;
        if (ft.value === "{" || ft.value === "[") depth += 1;
        else if ((ft.value === "}" || ft.value === "]") && depth > 0) depth -= 1;
        if (
          depth === 0 &&
          !ft.quoted &&
          (ft.value.toLowerCase() === "overflowing" || ft.value.toLowerCase() === "overflow") &&
          f + 2 < tokens.length &&
          tokens[f + 1].value === ","
        ) {
          const val = tokens[f + 2].value.toLowerCase();
          if (["false", "f", "no", "n", "0"].includes(val)) allowOverflow = false;
          else if (["true", "t", "yes", "y", "1"].includes(val)) allowOverflow = true;
        }
        f += 1;
      }
    }

    // Check missing files in `use:` and `link:` directives
    if ((head.value === "use" || head.value === "link") && i < tokens.length && (tokens[i].value === ":" || tokens[i].value === ",")) {
      let u = i + 1;
      while (u < tokens.length && tokens[u].value !== ";") {
        const refTok = tokens[u++];
        if (refTok.value === ",") continue;
        if (docDir && refTok.value && refTok.value !== "common.msh" && refTok.value !== "default.dea") {
          const resolved = path.isAbsolute(refTok.value)
            ? refTok.value
            : path.resolve(docDir, refTok.value);
          if (!fs.existsSync(resolved)) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(refTok),
                `Cannot find referenced file '${refTok.value}'.`,
                vscode.DiagnosticSeverity.Warning
              )
            );
          }
        }
      }
    }

    // Unknown datatype / statement keyword in .sma/.cma
    if (
      !isSchemeOrDea &&
      !head.quoted &&
      !KNOWN_TYPES.has(head.value) &&
      !HEADER_KEYWORDS.has(head.value) &&
      !datatypes.has(head.value)
    ) {
      diagnostics.push(
        new vscode.Diagnostic(
          makeRange(head),
          `Unknown datatype or statement '${head.value}'.`,
          vscode.DiagnosticSeverity.Error
        )
      );
    }

    // Missing separator after datatype in .sma/.cma
    if (
      !isSchemeOrDea &&
      (KNOWN_TYPES.has(head.value) || datatypes.has(head.value)) &&
      i < tokens.length &&
      tokens[i].value !== "," &&
      tokens[i].value !== ":" &&
      tokens[i].value !== "["
    ) {
      diagnostics.push(
        new vscode.Diagnostic(
          makeRange(tokens[i]),
          `Expected ',', ':', or '[' after datatype '${head.value}', found '${tokens[i].value}'.`,
          vscode.DiagnosticSeverity.Error
        )
      );
    }

    let sawPartition = false;
    let bracketTok = null;
    let partSpec = null;
    if (i < tokens.length && tokens[i].value === "[") {
      sawPartition = true;
      bracketTok = tokens[i++];
      const parts = [];
      let cur = "";
      let depth = 0;
      while (i < tokens.length) {
        const t = tokens[i++];
        if (t.value === "[") {
          depth += 1;
          cur += t.value;
        } else if (t.value === "]") {
          if (depth === 0) {
            if (cur.trim()) parts.push(cur.trim());
            break;
          }
          depth -= 1;
          cur += t.value;
        } else if (t.value === "," && depth === 0) {
          parts.push(cur.trim());
          cur = "";
        } else {
          cur += t.value;
        }
      }
      partSpec = parsePartitionRules(parts);
      if (partSpec.sizeCount > 1) {
        diagnostics.push(
          new vscode.Diagnostic(
            makeRange(bracketTok),
            "Cannot fixate a container's size more than once.",
            vscode.DiagnosticSeverity.Error
          )
        );
      }
    }

    // Opt-in / locked partition check from workspace/use: .msh schemes
    if (!isSchemeOrDea && sawPartition && bracketTok) {
      const dtypeDef = datatypes.get(head.value);
      if (dtypeDef && dtypeDef.stypes.length > 0) {
        const hasPartitionable = dtypeDef.stypes.some((sn) => {
          const sd = stypes.get(sn);
          return sd && sd.partition.length > 0 && !sd.partition.includes("locked") && !sd.partition.includes("none");
        });
        const isLocked = dtypeDef.stypes.some((sn) => {
          const sd = stypes.get(sn);
          return sd && sd.partition.includes("locked");
        });
        if (!hasPartitionable) {
          diagnostics.push(
            new vscode.Diagnostic(
              makeRange(bracketTok),
              isLocked
                ? `Datatype '${head.value}' uses a locked stype and cannot be partitioned.`
                : `Datatype '${head.value}' does not allow partitioning.`,
              vscode.DiagnosticSeverity.Error
            )
          );
        }
      }
    }

    // Custom struct/tuple validation (e.g., rgb fields & bounds)
    if (!isSchemeOrDea && datatypes.has(head.value)) {
      const customDef = datatypes.get(head.value);
      if (customDef.fields && customDef.fields.length > 0) {
        if (i < tokens.length && tokens[i].value === "," && i + 2 < tokens.length) {
          const idTok = tokens[i + 1];
          const sepTok = tokens[i + 2];
          if (sepTok.value === ":" || sepTok.value === ",") {
            const isBrace = sepTok.value === "," && i + 3 < tokens.length && tokens[i + 3].value === "{";
            const closer = isBrace ? "}" : ";";
            let v = isBrace ? i + 4 : i + 3;
            const items = [];
            while (v < tokens.length) {
              const t = tokens[v++];
              if (t.value === closer) break;
              if (t.value === ",") continue;
              items.push(t);
            }
            if (sepTok.value === ":" || isBrace) {
              validateStructItems(items, customDef, idTok, diagnostics);
            }
          }
        }
      }
    }

    // Strict type validation for int, boo, flo, dob, chr, uni, hex entries & compound entries
    if (
      !isSchemeOrDea &&
      ["int", "boo", "flo", "dob", "chr", "uni", "hex"].includes(head.value) &&
      i + 1 < tokens.length &&
      tokens[i].value === ","
    ) {
      let valStart = i + 2;
      if (valStart < tokens.length && (tokens[valStart].value === "," || tokens[valStart].value === ":")) {
        const sep = tokens[valStart].value;
        valStart += 1;
        const isBrace = sep === "," && valStart < tokens.length && tokens[valStart].value === "{";
        const closer = isBrace ? "}" : ";";
        let v = isBrace ? valStart + 1 : valStart;
        while (v < tokens.length) {
          const item = tokens[v++];
          if (item.value === closer) break;
          if (item.value === ",") continue;
          const display = item.skip ? item.value : item.value;
          if (head.value === "int" && (item.quoted || item.skip || !NUM_RE.test(item.value))) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(item),
                `Invalid integer value '${item.skip ? "<string>" : display}'.`,
                vscode.DiagnosticSeverity.Error
              )
            );
          } else if (head.value === "boo" && (item.quoted || item.skip || !BOOL_RE.test(item.value))) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(item),
                `Invalid boolean value '${item.skip ? "<string>" : display}'.`,
                vscode.DiagnosticSeverity.Error
              )
            );
          } else if ((head.value === "flo" || head.value === "dob") && (item.quoted || item.skip || !NUM_RE.test(item.value))) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(item),
                `Invalid float value '${item.skip ? "<string>" : display}'.`,
                vscode.DiagnosticSeverity.Error
              )
            );
          } else if (head.value === "uni" && (item.quoted || item.skip || !UINT_RE.test(item.value))) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(item),
                `Invalid unsigned integer '${item.skip ? "<string>" : display}' (must be >= 0).`,
                vscode.DiagnosticSeverity.Error
              )
            );
          } else if (head.value === "chr" && item.value.length !== 1) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(item),
                `Character (chr) must be exactly 1 character, got '${display}'.`,
                vscode.DiagnosticSeverity.Error
              )
            );
          } else if (head.value === "hex" && (item.quoted || item.skip || !HEX_RE.test(item.value))) {
            diagnostics.push(
              new vscode.Diagnostic(
                makeRange(item),
                `Invalid hexadecimal value '${item.skip ? "<string>" : display}'.`,
                vscode.DiagnosticSeverity.Error
              )
            );
          }
        }
      }
    }

    // Validate values inside partitioned arr[int]/arr[boo] and rec[int]/rec[boo]
    if (
      !isSchemeOrDea &&
      partSpec &&
      (partSpec.defaultType === "int" || partSpec.defaultType === "boo") &&
      (head.value === "arr" || head.value === "rec") &&
      i + 1 < tokens.length &&
      tokens[i].value === ","
    ) {
      let bodyStart = i + 2; // skip ',' and container name
      if (bodyStart < tokens.length && (tokens[bodyStart].value === ":" || tokens[bodyStart].value === ",")) {
        const sep = tokens[bodyStart].value;
        bodyStart += 1;
        const isBrace = sep === "," && bodyStart < tokens.length && tokens[bodyStart].value === "{";
        const closer = isBrace ? "}" : ";";
        let v = isBrace ? bodyStart + 1 : bodyStart;
        const expectType = partSpec.defaultType;
        if (head.value === "arr") {
          while (v < tokens.length) {
            const item = tokens[v++];
            if (item.value === closer) break;
            if (item.value === "," || item.value === "{" || item.value === "}") continue;
            if (expectType === "int" && (item.quoted || item.skip || !NUM_RE.test(item.value))) {
              diagnostics.push(
                new vscode.Diagnostic(
                  makeRange(item),
                  `Invalid integer value '${item.skip ? "<string>" : item.value}' for arr[int].`,
                  vscode.DiagnosticSeverity.Error
                )
              );
            } else if (expectType === "boo" && (item.quoted || item.skip || !BOOL_RE.test(item.value))) {
              diagnostics.push(
                new vscode.Diagnostic(
                  makeRange(item),
                  `Invalid boolean value '${item.skip ? "<string>" : item.value}' for arr[boo].`,
                  vscode.DiagnosticSeverity.Error
                )
              );
            }
          }
        } else {
          // rec[int] / rec[boo]: validate every value after `key,`
          while (v < tokens.length) {
            const keyTok = tokens[v++];
            if (keyTok.value === closer) break;
            if (keyTok.value === ",") continue;
            if (v >= tokens.length || tokens[v].value !== ",") continue;
            v += 1; // skip ','
            if (v >= tokens.length) break;
            const item = tokens[v++];
            if (expectType === "int" && (item.quoted || item.skip || !NUM_RE.test(item.value))) {
              diagnostics.push(
                new vscode.Diagnostic(
                  makeRange(item),
                  `Invalid integer value '${item.skip ? "<string>" : item.value}' for rec[int].`,
                  vscode.DiagnosticSeverity.Error
                )
              );
            } else if (expectType === "boo" && (item.quoted || item.skip || !BOOL_RE.test(item.value))) {
              diagnostics.push(
                new vscode.Diagnostic(
                  makeRange(item),
                  `Invalid boolean value '${item.skip ? "<string>" : item.value}' for rec[boo].`,
                  vscode.DiagnosticSeverity.Error
                )
              );
            }
          }
        }
      }
    }

    // Missing identifier or duplicate key check for `<type>, <id> ...`
    if (
      !isSchemeOrDea &&
      (KNOWN_TYPES.has(head.value) || datatypes.has(head.value)) &&
      i < tokens.length &&
      tokens[i].value === ","
    ) {
      if (i + 1 >= tokens.length || [",", ":", ";", "{", "}"].includes(tokens[i + 1].value)) {
        diagnostics.push(
          new vscode.Diagnostic(
            makeRange(tokens[i]),
            `Missing identifier after '${head.value},'.`,
            vscode.DiagnosticSeverity.Error
          )
        );
      } else {
        const keyTok = tokens[i + 1];
        if (seenKeys.has(keyTok.value) && !allowOverflow) {
          diagnostics.push(
            new vscode.Diagnostic(
              makeRange(keyTok),
              `Duplicate key '${keyTok.value}' is not allowed when overflowing is disabled.`,
              vscode.DiagnosticSeverity.Error
            )
          );
        } else if (!seenKeys.has(keyTok.value)) {
          seenKeys.set(keyTok.value, keyTok);
        }
      }
    }

    // Validate values inside ranged arr[... ~int / ~boo] containers
    if (
      !isSchemeOrDea &&
      partSpec &&
      partSpec.rules.length > 0 &&
      head.value === "arr" &&
      i + 1 < tokens.length &&
      tokens[i].value === ","
    ) {
      let bodyStart = i + 2;
      if (bodyStart < tokens.length && (tokens[bodyStart].value === ":" || tokens[bodyStart].value === ",")) {
        const sep = tokens[bodyStart].value;
        bodyStart += 1;
        const isBrace = sep === "," && bodyStart < tokens.length && tokens[bodyStart].value === "{";
        const closer = isBrace ? "}" : ";";
        let v = isBrace ? bodyStart + 1 : bodyStart;
        const items = [];
        while (v < tokens.length) {
          const t = tokens[v++];
          if (t.value === closer) break;
          if (t.value === ",") continue;
          if (t.value === "{") {
            const grp = [];
            while (v < tokens.length) {
              const g = tokens[v++];
              if (g.value === "}") break;
              if (g.value === ",") continue;
              grp.push(g);
            }
            items.push({ isGroup: true, grp });
          } else {
            items.push({ isGroup: false, tok: t });
          }
        }
        for (let idx = 0; idx < items.length; idx += 1) {
          const slotType = typeForSlot(partSpec, idx, items.length);
          if (slotType !== "int" && slotType !== "boo") continue;
          const checkToks = items[idx].isGroup ? items[idx].grp : [items[idx].tok];
          for (const ct of checkToks) {
            if (slotType === "int" && (ct.quoted || ct.skip || !NUM_RE.test(ct.value))) {
              diagnostics.push(
                new vscode.Diagnostic(
                  makeRange(ct),
                  `Invalid integer value '${ct.skip ? "<string>" : ct.value}' at slot ${idx}.`,
                  vscode.DiagnosticSeverity.Error
                )
              );
            } else if (slotType === "boo" && (ct.quoted || ct.skip || !BOOL_RE.test(ct.value))) {
              diagnostics.push(
                new vscode.Diagnostic(
                  makeRange(ct),
                  `Invalid boolean value '${ct.skip ? "<string>" : ct.value}' at slot ${idx}.`,
                  vscode.DiagnosticSeverity.Error
                )
              );
            }
          }
        }
      }
    }

    // Track repeated scalar entries for auto-block suggestions (.sma/.cma)
    if (!isSchemeOrDea && optLevel !== "preserve") {
      if (
        SCALAR_TYPES.has(head.value) &&
        i + 1 < tokens.length &&
        tokens[i].value === ","
      ) {
        const last = scalarRuns[scalarRuns.length - 1];
        if (last && last.type === head.value) {
          last.count += 1;
        } else {
          scalarRuns.push({ type: head.value, count: 1, firstTok: head });
        }
      } else if (HEADER_KEYWORDS.has(head.value) || KNOWN_TYPES.has(head.value)) {
        scalarRuns.push({ type: null, count: 0, firstTok: head });
      }
    }

    // Check homogeneous unpartitioned arr/rec blocks for partition hints
    if (
      !isSchemeOrDea &&
      optLevel !== "preserve" &&
      (head.value === "arr" || head.value === "rec") &&
      i < tokens.length &&
      tokens[i].value === ","
    ) {
      const startTok = head;
      let j = i + 1;
      while (j < tokens.length && tokens[j].value !== ":" && tokens[j].value !== ";" && tokens[j].value !== "{") {
        j += 1;
      }
      if (j < tokens.length && (tokens[j].value === ":" || tokens[j].value === "{")) {
        const opener = tokens[j].value;
        const closer = opener === "{" ? "}" : ";";
        const foundTypes = new Set();
        let itemCount = 0;
        let k = j + 1;
        let depth = 0;
        while (k < tokens.length) {
          const t = tokens[k++];
          if (t.value === "{") depth += 1;
          else if (t.value === "}") {
            if (closer === "}" && depth === 0) break;
            depth = Math.max(0, depth - 1);
          } else if (t.value === closer && depth === 0) {
            break;
          } else if (depth === 0 && KNOWN_TYPES.has(t.value) && k < tokens.length && tokens[k].value === ",") {
            foundTypes.add(t.value);
            itemCount += 1;
          }
        }
        if (foundTypes.size === 1 && itemCount >= 2) {
          const onlyType = Array.from(foundTypes)[0];
          const diag = new vscode.Diagnostic(
            makeRange(startTok),
            `Optimization: homogeneous ${head.value} can be partitioned as '${head.value}[${onlyType}]'.`,
            vscode.DiagnosticSeverity.Hint
          );
          diag.source = "apstrac-manual";
          diag.code = "partition-homogeneous";
          diagnostics.push(diag);
        }
      }
    }

    // Advance to end of top-level statement
    // For `rec:` / `arr:` auto container blocks, consume nested `name: ...;` sub-blocks
    // until the outer closing `;` so inner containers aren't treated as top-level statements.
    let depth = 0;
    let sawTerminator = false;
    if (
      !isSchemeOrDea &&
      (head.value === "rec" || head.value === "arr") &&
      i < tokens.length &&
      tokens[i].value === ":"
    ) {
      i += 1; // skip outer ':'
      while (i < tokens.length) {
        const t = tokens[i++];
        if (t.value === ";") {
          sawTerminator = true;
          break;
        }
        if (t.value === ",") continue;
        // Consume nested sub-block (`name: ...;` or `name, { ... }`)
        if (i < tokens.length && tokens[i].value === ":") {
          i += 1;
          let innerDepth = 0;
          while (i < tokens.length) {
            const inner = tokens[i++];
            if (inner.value === "{" || inner.value === "[") innerDepth += 1;
            else if ((inner.value === "}" || inner.value === "]") && innerDepth > 0) innerDepth -= 1;
            else if (inner.value === ";" && innerDepth === 0) break;
          }
        } else if (
          i + 1 < tokens.length &&
          tokens[i].value === "," &&
          tokens[i + 1].value === "{"
        ) {
          i += 2;
          let innerDepth = 1;
          while (i < tokens.length && innerDepth > 0) {
            const inner = tokens[i++];
            if (inner.value === "{") innerDepth += 1;
            else if (inner.value === "}") innerDepth -= 1;
          }
        }
      }
    } else {
      while (i < tokens.length) {
        const t = tokens[i++];
        if (t.value === "{" || t.value === "[") depth += 1;
        else if ((t.value === "}" || t.value === "]") && depth > 0) depth -= 1;
        else if (t.value === ";" && depth === 0) {
          sawTerminator = true;
          break;
        }
      }
    }
    if (!sawTerminator && tokens.length > 0 && !head.skip) {
      diagnostics.push(
        new vscode.Diagnostic(
          makeRange(head),
          `Missing ';' terminator for statement starting with '${head.value}'.`,
          vscode.DiagnosticSeverity.Error
        )
      );
    }
  }

  // Emit repeated-entry auto-block hints based on optimizationLevel
  const threshold = optLevel === "aggressive" ? 2 : 3;
  for (const run of scalarRuns) {
    if (run.type && run.count >= threshold) {
      const diag = new vscode.Diagnostic(
        makeRange(run.firstTok),
        `Optimization (${optLevel}): ${run.count} consecutive '${run.type}' entries can be grouped into a '${run.type}:' auto block.`,
        vscode.DiagnosticSeverity.Hint
      );
      diag.source = "apstrac-manual";
      diag.code = "group-auto";
      diagnostics.push(diag);
    }
  }

  return diagnostics;
}

const semanticProvider = {
  provideDocumentSemanticTokens(document) {
    const builder = new vscode.SemanticTokensBuilder(LEGEND);
    const { tokens } = lexDocument(document.getText());
    const { datatypes } = getEffectiveSchemes(document);
    let i = 0;

    const readBracketParts = () => {
      if (i >= tokens.length || tokens[i].value !== "[") return null;
      i += 1;
      const parts = [];
      let cur = "";
      let depth = 0;
      while (i < tokens.length) {
        const t = tokens[i++];
        if (t.value === "[") {
          depth += 1;
          cur += t.value;
        } else if (t.value === "]") {
          if (depth === 0) {
            if (cur.trim()) parts.push(cur.trim());
            return parsePartitionRules(parts);
          }
          depth -= 1;
          cur += t.value;
        } else if (t.value === "," && depth === 0) {
          parts.push(cur.trim());
          cur = "";
        } else {
          cur += t.value;
        }
      }
      return null;
    };

    const emitScopeItems = (spec, terminator) => {
      const items = [];
      while (i < tokens.length) {
        const t = tokens[i];
        if (t.value === terminator) {
          i += 1;
          break;
        }
        if (t.value === ",") {
          i += 1;
          continue;
        }
        if (t.value === "{") {
          i += 1;
          const group = [];
          while (i < tokens.length) {
            const g = tokens[i++];
            if (g.value === "}") break;
            if (g.value === ",") continue;
            group.push(g);
          }
          items.push({ isGroup: true, group });
        } else {
          items.push({ isGroup: false, tok: tokens[i++] });
        }
      }
      const total = items.length;
      for (let idx = 0; idx < total; idx += 1) {
        const slotType = typeForSlot(spec, idx, total);
        const item = items[idx];
        if (item.isGroup) {
          for (const g of item.group) {
            pushToken(builder, g, classifyValue(g, slotType));
          }
        } else {
          pushToken(builder, item.tok, classifyValue(item.tok, slotType));
        }
      }
    };

    const emitShelfItems = (spec, terminator) => {
      while (i < tokens.length) {
        const t = tokens[i];
        if (t.value === terminator) {
          i += 1;
          return;
        }
        if (t.value === ",") {
          i += 1;
          continue;
        }
        const keyTok = tokens[i++];
        if (i >= tokens.length) return;
        const sep = tokens[i++];
        if (sep.value === ",") {
          if (spec.defaultType === "str" || spec.defaultType === "int" || spec.defaultType === "boo") {
            pushToken(builder, keyTok, "property");
          }
          if (i < tokens.length) {
            const valTok = tokens[i++];
            if (valTok.value === "{") {
              while (i < tokens.length && tokens[i].value !== "}") {
                const g = tokens[i++];
                if (g.value === ",") continue;
                pushToken(builder, g, classifyValue(g, spec.defaultType));
              }
              if (i < tokens.length) i += 1;
            } else {
              pushToken(builder, valTok, classifyValue(valTok, spec.defaultType));
            }
          }
        }
      }
    };

    while (i < tokens.length) {
      const head = tokens[i++];
      if (head.skip || head.value === ";") continue;

      if (head.value === "box") {
        // Consume optional header or identifier row-partition `[str::int::boo]`
        let rowTypes = [];
        const readMoldTypes = () => {
          if (i >= tokens.length || tokens[i].value !== "[") return [];
          i += 1;
          let raw = "";
          let depth = 0;
          while (i < tokens.length) {
            const t = tokens[i++];
            if (t.value === "[") {
              depth += 1;
              raw += t.value;
            } else if (t.value === "]") {
              if (depth === 0) break;
              depth -= 1;
              raw += t.value;
            } else {
              raw += t.value;
            }
          }
          return raw.split("::").map((s) => s.trim()).filter(Boolean);
        };
        rowTypes = readMoldTypes();
        if (i < tokens.length && tokens[i].value === ",") {
          i += 1; // ','
          if (i < tokens.length) {
            pushToken(builder, tokens[i], "property");
            i += 1; // name token
          }
          if (rowTypes.length === 0) {
            rowTypes = readMoldTypes();
          }
          if (i < tokens.length && (tokens[i].value === ":" || (tokens[i].value === "," && i + 1 < tokens.length && tokens[i + 1].value === "{"))) {
            const isBrace = tokens[i].value === ",";
            const terminator = isBrace ? "}" : ";";
            i += isBrace ? 2 : 1;
            let rowIdx = 0;
            while (i < tokens.length) {
              const t = tokens[i];
              if (t.value === terminator) {
                i += 1;
                break;
              }
              if (t.value === ",") {
                i += 1;
                continue;
              }
              if (t.value === ":" && i + 1 < tokens.length && tokens[i + 1].value === ":") {
                i += 2;
                rowIdx += 1;
                continue;
              }
              // Explicit cell: `<type>, <value>`
              if (
                !t.quoted &&
                (KNOWN_TYPES.has(t.value) || datatypes.has(t.value)) &&
                i + 1 < tokens.length &&
                tokens[i + 1].value === ","
              ) {
                const cellType = t.value;
                pushToken(builder, t, "type");
                i += 2; // skip type & ','
                if (i < tokens.length) {
                  const valTok = tokens[i++];
                  pushToken(builder, valTok, classifyValue(valTok, cellType));
                }
              } else {
                const valTok = tokens[i++];
                const cellType = rowIdx < rowTypes.length ? rowTypes[rowIdx] : "any";
                pushToken(builder, valTok, classifyValue(valTok, cellType));
              }
            }
          }
        }
      } else if (head.value === "arr" || head.value === "rec") {
        const spec = readBracketParts() || { defaultType: null, rules: [] };
        if (i < tokens.length && tokens[i].value === ",") {
          i += 1;
          i += 1; // name token
          if (i < tokens.length && tokens[i].value === ":") {
            i += 1;
            if (head.value === "arr") emitScopeItems(spec, ";");
            else emitShelfItems(spec, ";");
          } else if (i + 1 < tokens.length && tokens[i].value === "," && tokens[i + 1].value === "{") {
            i += 2;
            if (head.value === "arr") emitScopeItems(spec, "}");
            else emitShelfItems(spec, "}");
          }
        }
      } else if (head.value === "str" && i < tokens.length && tokens[i].value === ":") {
        i += 1;
        emitShelfItems({ defaultType: "str", rules: [] }, ";");
      } else if (datatypes.has(head.value)) {
        pushToken(builder, head, "type");
        if (i < tokens.length && tokens[i].value === ":") {
          i += 1;
          while (i < tokens.length && tokens[i].value !== ";") {
            const k = tokens[i++];
            if (k.value === ",") continue;
            if (i < tokens.length && (tokens[i].value === "," || tokens[i].value === ":")) {
              pushToken(builder, k, "property");
              const sep = tokens[i++];
              if (sep.value === "," && i < tokens.length && tokens[i].value === "{") {
                i += 1;
                while (i < tokens.length && tokens[i].value !== "}") i += 1;
                if (i < tokens.length) i += 1;
              }
            }
          }
        }
      }
    }

    return builder.build();
  },
};

const completionProvider = {
  provideCompletionItems(document, position) {
    const linePrefix = document.lineAt(position).text.slice(0, position.character);
    const items = [];
    const { stypes, datatypes } = getEffectiveSchemes(document);

    const add = (label, kind, detail, insertText) => {
      const item = new vscode.CompletionItem(label, kind);
      if (detail) item.detail = detail;
      if (insertText) item.insertText = new vscode.SnippetString(insertText);
      items.push(item);
    };

    if (document.languageId === "manual-msh") {
      // Stype references after '&'
      if (/&[A-Za-z0-9_]*$/.test(linePrefix)) {
        for (const field of ["OB", "ID", "VL"]) {
          add(field, vscode.CompletionItemKind.Variable, "Core Manual slot field");
        }
        for (const name of stypes.keys()) {
          add(name, vscode.CompletionItemKind.Struct, "Manual stype reference");
        }
        return items;
      }
      for (const kw of ["file", "use", "set", "dat"]) {
        add(kw, vscode.CompletionItemKind.Keyword, "MSH section", `${kw}:\n\t$0\n;`);
      }
      for (const prop of ["slots", "head", "body", "bind", "emit", "partition", "aliases", "host", "stypes", "fields", "default", "accept", "bounds", "type"]) {
        add(prop, vscode.CompletionItemKind.Property, "MSH v2 property");
      }
      for (const ev of ["value", "member", "item", "hoist", "group", "struct", "map", "list"]) {
        add(ev, vscode.CompletionItemKind.EnumMember, "Stype emit behavior");
      }
      for (const pv of ["locked", "range", "deep", "none"]) {
        add(pv, vscode.CompletionItemKind.EnumMember, "Stype partition capability");
      }
      return items;
    }

    if (document.languageId === "manual-dea") {
      for (const kw of ["file", "use", "ini", "dec", "enc"]) {
        add(kw, vscode.CompletionItemKind.Keyword, "DEA section", `${kw}:\n\t$0\n;`);
      }
      for (const ph of ["pre", "mid", "pos"]) {
        add(ph, vscode.CompletionItemKind.Module, "DEA phase", `${ph}, { $0 }`);
      }
      for (const opt of ["accept", "allow_comments", "allow_overflow", "normalize_newlines", "strip_bom", "parse", "apply_defaults", "enforce_partitions", "enforce_bounds", "sort_keys", "validate", "mode", "container_style", "indent", "preserve_metadata", "preserve_comments", "minify", "trailing_newline", "hook"]) {
        add(opt, vscode.CompletionItemKind.Property, "DEA option");
      }
      for (const mode of ["preserve", "explicit", "partitioned", "auto", "colon", "brace"]) {
        add(mode, vscode.CompletionItemKind.EnumMember, "DEA encoding value");
      }
      return items;
    }

    // .sma / .cma: booleans after `boo, name, `
    if (/\bboo\s*,\s*[A-Za-z_][A-Za-z0-9_]*\s*,\s*[A-Za-z0-9_]*$/.test(linePrefix)) {
      for (const b of ["true", "false", "yes", "no", "y", "n", "t", "f", "1", "0"]) {
        add(b, vscode.CompletionItemKind.Value, "Boolean literal");
      }
      return items;
    }

    // .sma / .cma: partition hints inside [...]
    if (/\[[^\]]*$/.test(linePrefix)) {
      for (const dt of datatypes.keys()) {
        add(dt, vscode.CompletionItemKind.Class, `Manual datatype (${datatypes.get(dt).host})`);
      }
      for (const op of [">>", "<<", "~", "|"]) {
        add(op, vscode.CompletionItemKind.Operator, "Partition / range operator");
      }
      return items;
    }

    // Default: core + uncommon + custom workspace datatypes and section keywords
    const seen = new Set();
    for (const core of ["str", "int", "boo", "any", "rec", "arr"]) {
      seen.add(core);
      add(core, vscode.CompletionItemKind.TypeParameter, "Core Manual datatype");
    }
    for (const unc of ["flo", "dob", "chr", "uni", "emp", "hex"]) {
      seen.add(unc);
      add(unc, vscode.CompletionItemKind.TypeParameter, "Uncommon Manual datatype (uncommon.msh)");
    }
    seen.add("box");
    add(
      "box",
      vscode.CompletionItemKind.Class,
      "Uncommon mold matrix datatype (uncommon.msh)",
      "box, ${1:myBox}[${2:str::int::boo}]:\n\t${3:A}, ${4:B} ::\n\t${5:1}, ${6:2} ::\n\t${7:true}, ${8:false};"
    );
    for (const [name, def] of datatypes.entries()) {
      if (seen.has(name)) continue;
      seen.add(name);
      const fieldsDesc =
        def.fields && def.fields.length > 0
          ? ` (${def.fields.map((f) => (f.bounds ? `${f.name}: ${f.type}[${f.bounds[0]}|${f.bounds[1]}]` : `${f.name}: ${f.type}`)).join(", ")})`
          : "";
      const insert =
        def.fields && def.fields.length > 0
          ? `${name}, \${1:id}: ${def.fields.map((f, idx) => `\${${idx + 2}:${f.name}}`).join(", ")};`
          : undefined;
      add(name, vscode.CompletionItemKind.Class, `Custom datatype -> ${def.host}${fieldsDesc}`, insert);
    }

    add("file", vscode.CompletionItemKind.Keyword, "File metadata header", "file:\n\toverflowing, ${1|true,false|}\n;");
    if (document.languageId === "manual-cma") {
      add("use", vscode.CompletionItemKind.Keyword, "Import .msh scheme", "use: '${1:common.msh}';");
      add("link", vscode.CompletionItemKind.Keyword, "Link .sma/.cma manual", "link:\n\t'${1:other.cma}';");
    }

    return items;
  },
};

function runPythonConversion(action, targetLang) {
  const editor = vscode.window.activeTextEditor;
  if (!editor) return;
  const doc = editor.document;
  const folders = vscode.workspace.workspaceFolders || [];
  let snakeSrc = null;
  for (const f of folders) {
    const candidate = path.join(f.uri.fsPath, "foundation", "flavors", "snake", "src");
    if (fs.existsSync(candidate)) {
      snakeSrc = candidate;
      break;
    }
  }
  if (!snakeSrc) {
    vscode.window.showErrorMessage("Could not locate foundation/flavors/snake/src in workspace.");
    return;
  }
  const pyCode = [
    "import sys",
    `sys.path.insert(0, ${JSON.stringify(snakeSrc)})`,
    "from manual import sma_to_json, sma_to_csv, cma_to_csv, sma_to_cma, cma_to_sma",
    "src = sys.stdin.read()",
    action === "smaToJson" ? "print(sma_to_json(src))"
      : action === "toCsv" ? (doc.languageId === "manual-cma" ? "print(cma_to_csv(src), end='')" : "print(sma_to_csv(src), end='')")
      : action === "smaToCma" ? "print(sma_to_cma(src), end='')"
      : "print(cma_to_sma(src), end='')",
  ].join("\n");

  const proc = execFile("python3", ["-c", pyCode], (err, stdout, stderr) => {
    if (err) {
      vscode.window.showErrorMessage(`Apstrac conversion failed: ${(stderr || err.message).trim()}`);
      return;
    }
    vscode.workspace.openTextDocument({ content: stdout, language: targetLang }).then((outDoc) => {
      vscode.window.showTextDocument(outDoc, vscode.ViewColumn.Beside);
    });
  });
  proc.stdin.write(doc.getText());
  proc.stdin.end();
}

function notifyTransform(mode) {
  const editor = vscode.window.activeTextEditor;
  if (!editor) return;
  const cfg = vscode.workspace.getConfiguration("apstrac.manual", editor.document.uri);
  const opt = cfg.get("optimizationLevel", "balanced");
  const lit = cfg.get("literalizationLevel", "auto");
  vscode.window.showInformationMessage(
    `Apstrac Manual (${mode}): optimizationLevel='${opt}', literalizationLevel='${lit}'. ` +
      "Use Python SimpleManual/ComplexManual .configure_encoding() & .encode() to rewrite files."
  );
}

function activate(context) {
  const semanticSelector = [{ language: "manual-sma" }, { language: "manual-cma" }];
  const allManualSelector = [
    { language: "manual-sma" },
    { language: "manual-cma" },
    { language: "manual-msh" },
    { language: "manual-dea" },
  ];

  const diagnosticCollection = vscode.languages.createDiagnosticCollection("apstrac-manual");
  const refresh = (doc) => {
    if (!doc) return;
    if (allManualSelector.some((s) => s.language === doc.languageId)) {
      diagnosticCollection.set(doc.uri, analyzeDiagnostics(doc));
    }
  };
  const rescanAndRefreshAll = () => {
    scanWorkspaceSchemes();
    vscode.workspace.textDocuments.forEach(refresh);
  };

  // Watch .msh files across the project so custom types update immediately
  const mshWatcher = vscode.workspace.createFileSystemWatcher("**/*.msh");
  mshWatcher.onDidCreate(rescanAndRefreshAll);
  mshWatcher.onDidChange(rescanAndRefreshAll);
  mshWatcher.onDidDelete(rescanAndRefreshAll);

  scanWorkspaceSchemes();

  context.subscriptions.push(
    diagnosticCollection,
    mshWatcher,
    vscode.languages.registerDocumentSemanticTokensProvider(semanticSelector, semanticProvider, LEGEND),
    vscode.languages.registerCompletionItemProvider(allManualSelector, completionProvider, "&", "[", ",", " "),
    vscode.workspace.onDidOpenTextDocument(refresh),
    vscode.workspace.onDidChangeTextDocument((e) => refresh(e.document)),
    vscode.workspace.onDidSaveTextDocument((doc) => {
      if (doc.languageId === "manual-msh") rescanAndRefreshAll();
      else refresh(doc);
    }),
    vscode.workspace.onDidCloseTextDocument((doc) => diagnosticCollection.delete(doc.uri)),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration("apstrac.manual")) {
        vscode.workspace.textDocuments.forEach(refresh);
      }
    }),
    vscode.commands.registerCommand("apstrac.manual.optimize", () => notifyTransform("optimize")),
    vscode.commands.registerCommand("apstrac.manual.literalize", () => notifyTransform("literalize")),
    vscode.commands.registerCommand("apstrac.manual.smaToJson", () => runPythonConversion("smaToJson", "json")),
    vscode.commands.registerCommand("apstrac.manual.toCsv", () => runPythonConversion("toCsv", "csv")),
    vscode.commands.registerCommand("apstrac.manual.smaToCma", () => runPythonConversion("smaToCma", "manual-cma")),
    vscode.commands.registerCommand("apstrac.manual.cmaToSma", () => runPythonConversion("cmaToSma", "manual-sma"))
  );

  vscode.workspace.textDocuments.forEach(refresh);
}

function deactivate() {}

module.exports = { activate, deactivate, parseMshText };
