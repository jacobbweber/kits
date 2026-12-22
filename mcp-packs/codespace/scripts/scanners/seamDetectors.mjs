/**
 * Pure deterministic external I/O boundary, frontend, database, auth & test-to-production coverage detectors.
 * Zero external dependencies, zero native binaries (ADR-0004).
 */
import { classifyMesoTier } from '../../src/core/graphPolicy.mjs';

const C_LIKE_LANGUAGES = new Set(['typescript', 'javascript', 'csharp', 'cpp', 'rust']);

/**
 * Strip comments from source text so regex seam matching does not fire on docstrings or commented examples.
 * Preserves line structure and string literals for accurate boundary matching.
 */
export function stripCommentsForSeamScan(content, language = '') {
  if (!content) return '';
  const lang = String(language || '').toLowerCase();
  const isPs = lang === 'powershell';
  const isPy = lang === 'python';
  const isCLike = C_LIKE_LANGUAGES.has(lang) || (!isPs && !isPy);

  let out = '';
  let i = 0;
  const len = content.length;

  while (i < len) {
    const ch = content[i];
    const next = i + 1 < len ? content[i + 1] : '';

    // PowerShell block comment <# ... #>
    if (isPs && ch === '<' && next === '#') {
      const end = content.indexOf('#>', i + 2);
      if (end === -1) break;
      out += content.slice(i, end + 2).replace(/[^\n]/g, ' ');
      i = end + 2;
      continue;
    }

    // C-like block comment /* ... */
    if (isCLike && ch === '/' && next === '*') {
      const end = content.indexOf('*/', i + 2);
      if (end === -1) break;
      out += content.slice(i, end + 2).replace(/[^\n]/g, ' ');
      i = end + 2;
      continue;
    }

    // C-like line comment //
    if (isCLike && ch === '/' && next === '/') {
      const nl = content.indexOf('\n', i + 2);
      if (nl === -1) break;
      out += '\n';
      i = nl + 1;
      continue;
    }

    // Python / PowerShell line comment #
    if ((isPy || isPs) && ch === '#') {
      const nl = content.indexOf('\n', i + 1);
      if (nl === -1) break;
      out += '\n';
      i = nl + 1;
      continue;
    }

    // Python triple-quoted docstrings/strings
    if (isPy && (ch === '"' || ch === "'") && content.slice(i, i + 3) === ch.repeat(3)) {
      const quote = ch.repeat(3);
      const end = content.indexOf(quote, i + 3);
      if (end === -1) {
        out += content.slice(i).replace(/[^\n]/g, ' ');
        break;
      }
      out += content.slice(i, end + 3).replace(/[^\n]/g, ' ');
      i = end + 3;
      continue;
    }

    // Preserve quoted strings verbatim (avoid treating // or # inside strings as comments)
    if (ch === '"' || ch === "'" || (isCLike && ch === '`')) {
      const quote = ch;
      out += ch;
      i += 1;
      while (i < len) {
        const sc = content[i];
        out += sc;
        if (sc === (isPs ? '`' : '\\') && i + 1 < len) {
          i += 1;
          out += content[i];
          i += 1;
          continue;
        }
        i += 1;
        if (sc === quote) break;
      }
      continue;
    }

    out += ch;
    i += 1;
  }

  return out;
}

/**
 * Strip line/block comments while preserving triple-quoted strings (used for SQL DDL/DML inside Python).
 */
export function stripLineCommentsOnly(content, language = '') {
  if (!content) return '';
  const lang = String(language || '').toLowerCase();
  const isPs = lang === 'powershell';
  const isPy = lang === 'python';
  const isCLike = C_LIKE_LANGUAGES.has(lang) || (!isPs && !isPy);

  let out = '';
  let i = 0;
  const len = content.length;

  while (i < len) {
    const ch = content[i];
    const next = i + 1 < len ? content[i + 1] : '';

    if (isPs && ch === '<' && next === '#') {
      const end = content.indexOf('#>', i + 2);
      if (end === -1) break;
      out += content.slice(i, end + 2).replace(/[^\n]/g, ' ');
      i = end + 2;
      continue;
    }
    if (isCLike && ch === '/' && next === '*') {
      const end = content.indexOf('*/', i + 2);
      if (end === -1) break;
      out += content.slice(i, end + 2).replace(/[^\n]/g, ' ');
      i = end + 2;
      continue;
    }
    if (isCLike && ch === '/' && next === '/') {
      const nl = content.indexOf('\n', i + 2);
      if (nl === -1) break;
      out += '\n';
      i = nl + 1;
      continue;
    }
    if ((isPy || isPs) && ch === '#') {
      const nl = content.indexOf('\n', i + 1);
      if (nl === -1) break;
      out += '\n';
      i = nl + 1;
      continue;
    }
    if (isPy && (ch === '"' || ch === "'") && content.slice(i, i + 3) === ch.repeat(3)) {
      const quote = ch.repeat(3);
      const end = content.indexOf(quote, i + 3);
      if (end === -1) {
        out += content.slice(i);
        break;
      }
      out += content.slice(i, end + 3);
      i = end + 3;
      continue;
    }
    if (ch === '"' || ch === "'" || (isCLike && ch === '`')) {
      const quote = ch;
      out += ch;
      i += 1;
      while (i < len) {
        const sc = content[i];
        out += sc;
        if (sc === (isPs ? '`' : '\\') && i + 1 < len) {
          i += 1;
          out += content[i];
          i += 1;
          continue;
        }
        i += 1;
        if (sc === quote) break;
      }
      continue;
    }

    out += ch;
    i += 1;
  }

  return out;
}

const SQL_RESERVED_NOISE = new Set([
  'select', 'from', 'where', 'table', 'values', 'set', 'into', 'exists', 'not',
  'if', 'the', 'a', 'an', 'this', 'that', 'temp', 'temporary', 'view', 'index',
  'unique', 'primary', 'key', 'foreign', 'default', 'null', 'order', 'group',
  'limit', 'offset', 'inner', 'left', 'right', 'outer', 'join', 'on', 'as',
  'add', 'and', 'or', 'all', 'end', 'new', 'old', 'alter', 'drop', 'create',
  'update', 'delete', 'insert', 'true', 'false', 'column', 'constraint',
  'trigger', 'schema', 'database', 'check', 'case', 'when', 'then', 'else',
  'begin', 'commit', 'rollback', 'pragma', 'varchar', 'text', 'integer',
  'boolean', 'datetime', 'timestamp', 'row', 'rows', 'data', 'item', 'items',
  'value', 'sqlite_master', 'sqlite_schema', 'dual', 'information_schema',
]);

function addCleanTable(set, raw) {
  if (!raw) return;
  const cleaned = String(raw).replace(/^[`"'\[]+|[`"'\]]+$/g, '').trim();
  if (!cleaned || cleaned.length < 2 || cleaned.length > 60) return;
  if (/^__.*__$/.test(cleaned) || /^_[a-z]{1,4}$/i.test(cleaned)) return;
  if (SQL_RESERVED_NOISE.has(cleaned.toLowerCase())) return;
  set.add(cleaned);
}

/**
 * Detect database schemas, migrations, and query owners across supported languages.
 */
export function detectDatabaseSeams(content, filePath = '', language = '', preStripped = null) {
  if (!content) return null;
  const lang = String(language || '').toLowerCase();
  const posixPath = String(filePath || '').replace(/\\/g, '/');
  const baseName = posixPath.split('/').pop() ?? posixPath;
  const sqlSafe = preStripped?.sqlSafe ?? stripLineCommentsOnly(content, lang);
  const codeSafe = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, lang);

  const roles = [];
  const tableSet = new Set();
  const opSet = new Set();
  let isSchema = false;
  let isMigration = false;
  let isQueryOwner = false;

  // 1. Schemas (DDL CREATE TABLE + ORM definitions)
  const createTableRe = /CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`"'\[]?([A-Za-z_][A-Za-z0-9_]{1,60})/gi;
  let m;
  while ((m = createTableRe.exec(sqlSafe)) !== null) {
    isSchema = true;
    opSet.add('ddl');
    addCleanTable(tableSet, m[1]);
  }
  const ormTableRe = /\b(?:pgTable|sqliteTable|mysqlTable)\s*\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]/g;
  while ((m = ormTableRe.exec(codeSafe)) !== null) {
    isSchema = true;
    addCleanTable(tableSet, m[1]);
  }
  const pyTablenameRe = /__tablename__\s*=\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]/g;
  while ((m = pyTablenameRe.exec(codeSafe)) !== null) {
    isSchema = true;
    addCleanTable(tableSet, m[1]);
  }
  const dbSetRe = /\bDbSet<\s*([A-Za-z_][A-Za-z0-9_]*)\s*>/g;
  while ((m = dbSetRe.exec(codeSafe)) !== null) {
    isSchema = true;
    addCleanTable(tableSet, m[1]);
  }
  if (
    /@Entity\b/.test(codeSafe) ||
    /\bnew\s+(?:mongoose\.)?Schema\s*\(/.test(codeSafe) ||
    /\btable!\s*\{\s*[A-Za-z_][A-Za-z0-9_]*/.test(codeSafe)
  ) {
    isSchema = true;
  }

  // 2. Migrations
  if (
    /(?:^|\/)(?:migrations?|alembic|prisma\/migrations|flyway)\//i.test(posixPath) ||
    /(?:migration|schema_v\d+)/i.test(baseName)
  ) {
    isMigration = true;
    opSet.add('ddl');
  }
  const alterTableRe = /ALTER\s+TABLE\s+[`"'\[]?([A-Za-z_][A-Za-z0-9_]{1,60})/gi;
  while ((m = alterTableRe.exec(sqlSafe)) !== null) {
    isMigration = true;
    opSet.add('ddl');
    addCleanTable(tableSet, m[1]);
  }
  if (/PRAGMA\s+user_version/i.test(sqlSafe)) {
    isMigration = true;
    opSet.add('ddl');
  }

  // 3. Query owners (uppercase SQL DML avoids English prose like "Select a file from the explorer" + DB driver/ORM calls)
  const selectRe = /\bSELECT\s+(?:DISTINCT\s+)?[\w*.,\s()]+?\s+FROM\s+[`"'\[]?([A-Za-z_][A-Za-z0-9_]{1,60})/g;
  while ((m = selectRe.exec(sqlSafe)) !== null) {
    isQueryOwner = true;
    opSet.add('read');
    addCleanTable(tableSet, m[1]);
  }
  const insertRe = /\bINSERT\s+(?:OR\s+\w+\s+)?INTO\s+[`"'\[]?([A-Za-z_][A-Za-z0-9_]{1,60})/g;
  while ((m = insertRe.exec(sqlSafe)) !== null) {
    isQueryOwner = true;
    opSet.add('write');
    addCleanTable(tableSet, m[1]);
  }
  const updateRe = /\bUPDATE\s+[`"'\[]?([A-Za-z_][A-Za-z0-9_]{1,60})\s+SET\b/g;
  while ((m = updateRe.exec(sqlSafe)) !== null) {
    isQueryOwner = true;
    opSet.add('write');
    addCleanTable(tableSet, m[1]);
  }
  const deleteRe = /\bDELETE\s+FROM\s+[`"'\[]?([A-Za-z_][A-Za-z0-9_]{1,60})/g;
  while ((m = deleteRe.exec(sqlSafe)) !== null) {
    isQueryOwner = true;
    opSet.add('write');
    addCleanTable(tableSet, m[1]);
  }
  if (
    /\b(?:sqlite3\.connect|cursor\.execute|DbContext|SqlConnection|NpgsqlConnection|PrismaClient|sqlx::query|ExecuteReader(?:Async)?|ExecuteNonQuery(?:Async)?|Invoke-Sqlcmd)\b/.test(
      codeSafe
    )
  ) {
    isQueryOwner = true;
  }

  if (isSchema) roles.push('schema');
  if (isMigration) roles.push('migration');
  if (isQueryOwner) roles.push('query_owner');

  if (roles.length === 0) return null;

  const tables = Array.from(tableSet).slice(0, 12);
  const operations = Array.from(opSet);

  return {
    roles,
    ...(tables.length > 0 ? { tables } : {}),
    ...(operations.length > 0 ? { operations } : {}),
  };
}

/**
 * Detect auth guards, token/session verification, RBAC checks, and secret vaults.
 */
export function detectAuthSeams(content, _filePath = '', language = '', preStripped = null) {
  if (!content) return null;
  const codeSafe = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, language);
  if (!codeSafe) return null;

  const roles = [];
  const mechSet = new Set();
  let hasGuard = false;
  let hasTokenSession = false;
  let hasRbac = false;
  let hasVault = false;

  // 1. Guards
  if (/\[\s*Authorize(?:\s*\(|[\s\]])|\bAuthorizeAttribute\b/.test(codeSafe)) {
    hasGuard = true;
    mechSet.add('authorize');
  }
  if (/\b(?:csrf_token|csrf_mismatch)\b/.test(codeSafe)) {
    hasGuard = true;
    mechSet.add('csrf');
  }
  if (
    /\b(?:require_auth|login_required|authMiddleware|requireAuth|verifyOrigin|canActivate|OAuth2PasswordBearer)\b/.test(
      codeSafe
    )
  ) {
    hasGuard = true;
    mechSet.add('auth-guard');
  }

  // 2. Token / Session
  if (/\b(?:jwt\.(?:sign|verify)|JwtSecurityToken|TokenValidationParameters)\b/.test(codeSafe)) {
    hasTokenSession = true;
    mechSet.add('jwt');
  }
  if (/\b(?:hmac\.compare_digest|timingSafeEqual|createHmac)\b/.test(codeSafe)) {
    hasTokenSession = true;
    mechSet.add('hmac');
  }
  if (/\b(?:bearer_token|pairLanToken)\b|['"]Authorization['"]/.test(codeSafe)) {
    hasTokenSession = true;
    mechSet.add('bearer');
  }
  if (/\b(?:getServerSession|verifyToken|verifyIdToken)\b/.test(codeSafe)) {
    hasTokenSession = true;
    mechSet.add('session');
  }
  if (/\b(?:bcrypt\.(?:hash|compare)|argon2\.(?:hash|verify))\b/.test(codeSafe)) {
    hasTokenSession = true;
    mechSet.add('password-hash');
  }

  // 3. RBAC
  if (/\bClaimsPrincipal\b/.test(codeSafe)) {
    hasRbac = true;
    mechSet.add('claims');
  }
  if (/\b(?:HasRole|RequireRole|RoleManager|is_admin)\b|\bRoles\s*=\s*['"]/.test(codeSafe)) {
    hasRbac = true;
    mechSet.add('rbac');
  }
  if (/\b(?:checkPermission|hasPermission|PermissionPolicy|RequirePolicy)\b/.test(codeSafe)) {
    hasRbac = true;
    mechSet.add('permissions');
  }

  // 4. Secret Vault / Credentials
  if (/\b(?:VaultSharp|VaultClient|AppRole|SecretClient|KeyVault|get_vault_manager|VaultToken)\b/.test(codeSafe)) {
    hasVault = true;
    mechSet.add('vault');
  }
  if (/\b(?:Get-Credential|PSCredential|ConvertTo-SecureString)\b/.test(codeSafe)) {
    hasVault = true;
    mechSet.add('credentials');
  }

  if (hasGuard) roles.push('guard');
  if (hasTokenSession) roles.push('token_session');
  if (hasRbac) roles.push('rbac');
  if (hasVault) roles.push('secret_vault');

  if (roles.length === 0) return null;

  return {
    roles,
    ...(mechSet.size > 0 ? { mechanisms: Array.from(mechSet) } : {}),
  };
}

/**
 * Normalize a frontend or backend HTTP route pattern so dynamic segments match across stacks.
 * e.g. `/api/jobs/:id/cancel` -> `/api/jobs/{param}/cancel`, `/api/users/[id]` -> `/api/users/{param}`.
 */
export function normalizeRoutePattern(raw) {
  if (!raw) return null;
  let cleaned = String(raw).trim();
  const qIdx = cleaned.indexOf('?');
  if (qIdx !== -1) cleaned = cleaned.slice(0, qIdx);
  if (!cleaned.startsWith('/')) return null;
  cleaned = cleaned
    .replace(/\$\{[^}]+\}/g, '{param}')
    .replace(/\[([^\]]+)\]/g, '{param}')
    .replace(/<[^>]+>/g, '{param}')
    .replace(/:([A-Za-z_][A-Za-z0-9_]*)/g, '{param}')
    .replace(/\{[^}]+\}/g, '{param}')
    .replace(/\/+/g, '/');
  if (cleaned.length > 1 && cleaned.endsWith('/')) {
    cleaned = cleaned.slice(0, -1);
  }
  return cleaned === '/' ? '/' : cleaned.slice(0, 96);
}

/**
 * Detect backend HTTP route registrations across Python, TS/JS, C#, and Rust.
 */
export function detectBackendRoutes(content, filePath = '', language = '', preStripped = null) {
  if (!content) return null;
  const lang = String(language || '').toLowerCase();
  const posixPath = String(filePath || '').replace(/\\/g, '/');
  const codeSafe = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, lang);
  if (!codeSafe) return null;

  const routeSet = new Set();
  const frameworks = new Set();
  let m;

  if (lang === 'python') {
    const decRe =
      /@(?:app|router|bp|api)\.(?:get|post|put|patch|delete|route)\s*\(\s*(['"])(\/[^'"\n]*)\1/g;
    while ((m = decRe.exec(codeSafe)) !== null) {
      const norm = normalizeRoutePattern(m[2]);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('python-http');
      }
    }
    const eqRe = /(?:route|path|self\.path)\s*==\s*(['"])(\/api\/[^'"\n]*)\1/g;
    while ((m = eqRe.exec(codeSafe)) !== null) {
      const norm = normalizeRoutePattern(m[2]);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('python-http');
      }
    }
    const swRe = /(?:route|path|self\.path)\.startswith\(\s*(['"])(\/api\/[^'"\n]*)\1\s*\)/g;
    while ((m = swRe.exec(codeSafe)) !== null) {
      const raw = m[2].endsWith('/') ? `${m[2]}{param}` : m[2];
      const norm = normalizeRoutePattern(raw);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('python-http');
      }
    }
  } else if (lang === 'typescript' || lang === 'javascript') {
    const nextApiMatch = posixPath.match(/(?:^|\/)app\/(api\/.+?)\/route\.[jt]sx?$/i);
    if (nextApiMatch) {
      const norm = normalizeRoutePattern(`/${nextApiMatch[1]}`);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('nextjs');
      }
    }
    const expressRe =
      /\b(?:app|router|server)\.(?:get|post|put|patch|delete|all)\s*\(\s*(['"])(\/[^'"\n]*)\1/g;
    while ((m = expressRe.exec(codeSafe)) !== null) {
      const norm = normalizeRoutePattern(m[2]);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('express');
      }
    }
  } else if (lang === 'csharp') {
    let basePrefix = '';
    const classRouteMatch = codeSafe.match(/\[\s*Route\(\s*"([^"]+)"\s*\)\s*\]/);
    if (classRouteMatch) {
      basePrefix = classRouteMatch[1].startsWith('/')
        ? classRouteMatch[1]
        : `/${classRouteMatch[1]}`;
      basePrefix = basePrefix.replace(/\[controller\]/gi, '{param}');
    }
    const attrRe =
      /\[\s*Http(?:Get|Post|Put|Patch|Delete)(?:\(\s*"([^"]*)"\s*\))?\s*\]/g;
    while ((m = attrRe.exec(codeSafe)) !== null) {
      const sub = m[1] || '';
      const combined = basePrefix
        ? sub
          ? `${basePrefix}/${sub}`
          : basePrefix
        : sub.startsWith('/')
          ? sub
          : sub
            ? `/${sub}`
            : '';
      const norm = normalizeRoutePattern(combined);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('aspnet');
      }
    }
    const minApiRe = /\bMap(?:Get|Post|Put|Patch|Delete)\s*\(\s*"(\/[^"]+)"/g;
    while ((m = minApiRe.exec(codeSafe)) !== null) {
      const norm = normalizeRoutePattern(m[1]);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('aspnet');
      }
    }
  } else if (lang === 'rust') {
    const axumRe = /\.route\(\s*"(\/[^"]+)"/g;
    while ((m = axumRe.exec(codeSafe)) !== null) {
      const norm = normalizeRoutePattern(m[1]);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('rust-http');
      }
    }
    const actixRe = /#\[\s*(?:get|post|put|patch|delete)\(\s*"(\/[^"]+)"/g;
    while ((m = actixRe.exec(codeSafe)) !== null) {
      const norm = normalizeRoutePattern(m[1]);
      if (norm) {
        routeSet.add(norm);
        frameworks.add('rust-http');
      }
    }
  }

  if (routeSet.size === 0) return null;
  return {
    routes: Array.from(routeSet).slice(0, 24),
    framework: Array.from(frameworks)[0],
  };
}

/**
 * Extract candidate interface / trait / protocol names implemented by a class/struct/type.
 */
export function extractImplementedInterfaceNames(content, language = '', preStripped = null) {
  if (!content) return [];
  const lang = String(language || '').toLowerCase();
  const codeSafe = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, lang);
  if (!codeSafe) return [];

  const out = new Set();
  const pushClean = (raw) => {
    const stripped = String(raw || '')
      .replace(/<[^>]*>/g, '')
      .replace(/^\s*(?:public|protected|private|virtual)\s+/i, '')
      .trim();
    if (!stripped) return;
    const base = stripped.split(/[.:]/).pop()?.trim() ?? '';
    if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(base)) {
      out.add(base);
    }
  };

  let m;
  if (lang === 'typescript' || lang === 'javascript') {
    const tsRe =
      /\bclass\s+\w+(?:\s+extends\s+[\w.<>,\s]+)?\s+implements\s+([A-Za-z0-9_$,\s<>]+?)\s*\{/g;
    while ((m = tsRe.exec(codeSafe)) !== null) {
      for (const part of m[1].split(',')) pushClean(part);
    }
  } else if (lang === 'csharp') {
    const csRe =
      /\b(?:class|record|struct)\s+\w+(?:<[^>]+>)?(?:\s*\([^)]*\))?\s*:\s*([A-Za-z0-9_.,\s<>]+?)(?:\s+where\b|\s*\{)/g;
    while ((m = csRe.exec(codeSafe)) !== null) {
      for (const part of m[1].split(',')) pushClean(part);
    }
  } else if (lang === 'cpp') {
    const cppRe =
      /\b(?:class|struct)\s+\w+\s*:\s*((?:(?:public|protected|private)\s+)?[A-Za-z0-9_:,\s<>]+?)\s*\{/g;
    while ((m = cppRe.exec(codeSafe)) !== null) {
      for (const part of m[1].split(',')) pushClean(part);
    }
  } else if (lang === 'rust') {
    const rsRe = /\bimpl(?:<[^>]+>)?\s+([A-Za-z_][A-Za-z0-9_]*)(?:<[^>]+>)?\s+for\s+/g;
    while ((m = rsRe.exec(codeSafe)) !== null) {
      pushClean(m[1]);
    }
  } else if (lang === 'python') {
    const pyRe = /\bclass\s+\w+\(([^)\n]+)\):/g;
    while ((m = pyRe.exec(codeSafe)) !== null) {
      for (const part of m[1].split(',')) pushClean(part);
    }
  }

  return Array.from(out);
}

/**
 * Match frontend outgoing API endpoints to backend route handlers across clusters.
 */
export function resolveFullStackBridges(mesoNodes) {
  const byExactRoute = new Map();
  const byPrefixRoute = [];

  for (const node of mesoNodes ?? []) {
    const routes = node.backendRoutes?.routes ?? [];
    for (const raw of routes) {
      const norm = normalizeRoutePattern(raw);
      if (!norm) continue;
      if (!byExactRoute.has(norm)) byExactRoute.set(norm, []);
      byExactRoute.get(norm).push(node);
      if (norm.endsWith('/{param}') && norm.length > 9) {
        const prefix = norm.slice(0, -'/{param}'.length);
        if (prefix.split('/').filter(Boolean).length >= 2) {
          byPrefixRoute.push({ prefix, node, norm });
        }
      }
    }
  }

  const seen = new Set();
  const bridges = [];

  for (const src of mesoNodes ?? []) {
    const endpoints = src.frontendSeam?.apiEndpoints ?? [];
    if (endpoints.length === 0) continue;

    for (const rawEp of endpoints) {
      if (bridges.length >= 40) break;
      const normEp = normalizeRoutePattern(rawEp);
      if (!normEp) continue;

      let targets = byExactRoute.get(normEp) ?? [];
      if (targets.length === 0) {
        targets = byPrefixRoute
          .filter((entry) => normEp === entry.prefix || normEp.startsWith(`${entry.prefix}/`))
          .map((entry) => entry.node);
      }
      if (targets.length === 0) continue;

      const sortedTargets = [...targets].sort((a, b) => {
        const aDiff = a.clusterId !== src.clusterId ? 1 : 0;
        const bDiff = b.clusterId !== src.clusterId ? 1 : 0;
        return bDiff - aDiff;
      });

      for (const dst of sortedTargets) {
        if (dst.id === src.id) continue;
        const key = `${src.id}->${dst.id}::${normEp}`;
        if (seen.has(key)) continue;
        seen.add(key);
        bridges.push({
          sourceNodeId: src.id,
          targetNodeId: dst.id,
          sourceClusterId: src.clusterId,
          targetClusterId: dst.clusterId,
          endpoint: normEp,
        });
        break; // Keep 1 primary handler per frontend endpoint callsite
      }
    }
  }

  return bridges;
}

/**
 * Resolve UML Lollipop / Socket (provides / implements / requires) links across languages.
 */
export function resolveInterfaceWiring(mesoNodes, fileEdges, mesoEdges, rawContentByNodeId, isTestPathFn = null) {
  const nodeById = new Map((mesoNodes ?? []).map((n) => [n.id, n]));
  const edges =
    Array.isArray(fileEdges) && fileEdges.length > 0
      ? fileEdges
      : Array.isArray(mesoEdges)
        ? mesoEdges
        : [];

  // Map contract symbol name -> candidate contract MesoNodes (skip test files & 0-export stubs)
  const contractNodesBySymbol = new Map();
  const contractNodeIds = new Set();

  for (const node of mesoNodes ?? []) {
    if (isTestPathFn && isTestPathFn(node.filePath, node)) continue;
    const exportsList = Array.isArray(node.contractJson?.exports)
      ? node.contractJson.exports
      : [];
    const isContractNode = node.kind === 'contract' && exportsList.length > 0;
    if (isContractNode) contractNodeIds.add(node.id);

    for (const sym of exportsList) {
      if (typeof sym !== 'string' || !sym) continue;
      const looksLikeContract =
        isContractNode ||
        /^I[A-Z][A-Za-z0-9_]*$/.test(sym) ||
        /(?:Interface|Protocol|Trait)$/.test(sym);
      if (!looksLikeContract) continue;
      if (!contractNodesBySymbol.has(sym)) contractNodesBySymbol.set(sym, []);
      contractNodesBySymbol.get(sym).push(node);
      contractNodeIds.add(node.id);
    }

    // Also index contract filename stem (e.g. IVaultAuthClient.cs -> IVaultAuthClient)
    if (isContractNode) {
      const stem = String(node.name || '').replace(/\.[^.]+$/, '');
      if (stem && /^[A-Za-z_][A-Za-z0-9_]*$/.test(stem)) {
        if (!contractNodesBySymbol.has(stem)) contractNodesBySymbol.set(stem, []);
        if (!contractNodesBySymbol.get(stem).some((n) => n.id === node.id)) {
          contractNodesBySymbol.get(stem).push(node);
        }
      }
    }
  }

  // Adjacency lookups for disambiguating contract symbols & computing requiredBy
  const outgoingByNode = new Map();
  const incomingByNode = new Map();
  for (const e of edges) {
    if (!e?.source || !e?.target || e.source === e.target) continue;
    if (!outgoingByNode.has(e.source)) outgoingByNode.set(e.source, new Set());
    outgoingByNode.get(e.source).add(e.target);
    if (!incomingByNode.has(e.target)) incomingByNode.set(e.target, new Set());
    incomingByNode.get(e.target).add(e.source);
  }

  const implementsByNode = new Map();
  const implementedByContract = new Map();
  const implementsEdgeKeys = new Set();
  let implementationLinks = 0;

  for (const node of mesoNodes ?? []) {
    const raw = rawContentByNodeId?.get(node.id);
    if (!raw?.content) continue;
    const candidates = extractImplementedInterfaceNames(raw.content, raw.language);
    if (candidates.length === 0) continue;

    const importedTargets = outgoingByNode.get(node.id) ?? new Set();
    for (const sym of candidates) {
      const matches = (contractNodesBySymbol.get(sym) ?? []).filter(
        (c) => c.id !== node.id
      );
      if (matches.length === 0) continue;

      const importedMatch = matches.find((c) => importedTargets.has(c.id));
      const chosen = importedMatch ?? (matches.length === 1 ? matches[0] : null);
      if (!chosen) continue;

      const edgeKey = `${node.id}->${chosen.id}`;
      if (!implementsEdgeKeys.has(edgeKey)) {
        implementsEdgeKeys.add(edgeKey);
        implementationLinks += 1;
      }

      if (!implementsByNode.has(node.id)) implementsByNode.set(node.id, []);
      if (!implementsByNode.get(node.id).some((x) => x.nodeId === chosen.id && x.symbol === sym)) {
        implementsByNode.get(node.id).push({
          nodeId: chosen.id,
          name: chosen.name,
          filePath: chosen.filePath,
          clusterId: chosen.clusterId,
          symbol: sym,
        });
      }

      if (!implementedByContract.has(chosen.id)) implementedByContract.set(chosen.id, []);
      if (!implementedByContract.get(chosen.id).some((x) => x.nodeId === node.id)) {
        implementedByContract.get(chosen.id).push({
          nodeId: node.id,
          name: node.name,
          filePath: node.filePath,
          clusterId: node.clusterId,
          symbol: sym,
        });
      }
    }
  }

  const wiringByNodeId = new Map();
  let satisfiedContracts = 0;

  for (const node of mesoNodes ?? []) {
    const implContracts = implementsByNode.get(node.id) ?? [];
    const implBy = implementedByContract.get(node.id) ?? [];
    const implByIds = new Set(implBy.map((x) => x.nodeId));
    const requiredBy = [];

    if (contractNodeIds.has(node.id)) {
      if (implBy.length > 0) satisfiedContracts += 1;
      for (const callerId of incomingByNode.get(node.id) ?? []) {
        if (implByIds.has(callerId)) continue;
        const caller = nodeById.get(callerId);
        if (!caller) continue;
        requiredBy.push({
          nodeId: caller.id,
          name: caller.name,
          filePath: caller.filePath,
          clusterId: caller.clusterId,
        });
      }
      requiredBy.sort((a, b) => a.name.localeCompare(b.name));
    }

    if (implContracts.length > 0 || implBy.length > 0 || requiredBy.length > 0) {
      wiringByNodeId.set(node.id, {
        ...(implContracts.length > 0 ? { implementsContracts: implContracts.slice(0, 12) } : {}),
        ...(implBy.length > 0 ? { implementedBy: implBy.slice(0, 12) } : {}),
        ...(requiredBy.length > 0 ? { requiredBy: requiredBy.slice(0, 12) } : {}),
      });
    }
  }

  return {
    wiringByNodeId,
    implementsEdgeKeys,
    interfaceSummary: {
      totalContracts: contractNodeIds.size,
      satisfiedContracts,
      implementationLinks,
    },
  };
}

const NOISE_EVENTS = new Set([
  'click', 'dblclick', 'keydown', 'keyup', 'keypress', 'mousedown', 'mouseup', 'mousemove',
  'mouseenter', 'mouseleave', 'mouseover', 'mouseout', 'resize', 'scroll', 'focus', 'blur',
  'change', 'input', 'submit', 'load', 'unload', 'error', 'close', 'open', 'message', 'data',
  'end', 'exit', 'finish', 'drain', 'connect', 'disconnect', 'sigint', 'sigterm', 'sighup',
  'pointerdown', 'pointerup', 'pointermove', 'pointerenter', 'pointerleave', 'pointerout',
  'pointerover', 'wheel', 'contextmenu', 'copy', 'paste', 'cut', 'drop', 'dragover', 'dragstart',
  'dragend', 'hashchange', 'popstate', 'storage', 'visibilitychange', 'beforeunload',
  'domcontentloaded', 'abort', 'timeout', 'upgrade', 'connection', 'listening', 'headers',
  'response', 'request', 'ready', 'warn', 'info', 'debug', 'log', 'ping', 'pong', 'online',
  'offline', 'touchstart', 'touchend', 'touchmove', 'animationend', 'transitionend',
  // Electron webContents, HTMLMediaElement & Node child-process lifecycle events
  'before-input-event', 'closed', 'destroyed', 'did-fail-load', 'did-finish-load',
  'did-navigate', 'did-navigate-in-page', 'dom-ready', 'new-window', 'page-title-updated',
  'ready-to-show', 'render-process-gone', 'unresponsive', 'responsive', 'will-navigate',
  'ended', 'loadeddata', 'loadedmetadata', 'canplay', 'canplaythrough', 'play', 'pause',
  'playing', 'seeking', 'seeked', 'timeupdate', 'volumechange', 'waiting', 'stalled',
  'progress', 'crash', 'spawn', 'socket', 'revoked', 'uncaughtexception', 'unhandledrejection',
  'beforeexit', 'warning', 'lookup', 'secureconnect', 'resume', 'readable', 'pipe', 'unpipe',
  'line',
]);

function normalizeEventName(raw) {
  if (!raw) return null;
  const clean = String(raw).trim();
  if (clean.length < 3 || clean.length > 64) return null;
  if (!/^[A-Za-z][A-Za-z0-9_.:/-]*$/.test(clean)) return null;
  if (NOISE_EVENTS.has(clean.toLowerCase())) return null;
  return clean;
}

/**
 * Detect custom Pub-Sub / Event Bus emit and listen sites while filtering standard DOM/Node lifecycle events.
 */
export function detectEventBusSeams(content, language = '', preStripped = null) {
  if (!content) return null;
  const codeSafe = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, language);
  if (!codeSafe) return null;

  const emits = new Set();
  const listens = new Set();
  let m;

  const emitPatterns = [
    /\bnew\s+CustomEvent\s*\(\s*(['"])([^'"\n]+)\1/g,
    /\.(?:emit|publish|dispatch|trigger|send_signal|PublishAsync|RaiseEvent)\s*\(\s*(['"])([^'"\n]+)\1/g,
    /\bpostMessage\s*\(\s*\{\s*type\s*:\s*(['"])([^'"\n]+)\1/g,
  ];
  for (const re of emitPatterns) {
    while ((m = re.exec(codeSafe)) !== null) {
      const name = normalizeEventName(m[2]);
      if (name) emits.add(name);
    }
  }

  const listenPatterns = [
    /\baddEventListener\s*\(\s*(['"])([^'"\n]+)\1/g,
    /\.(?:on|once|subscribe|listen|Subscribe|RegisterHandler)\s*\(\s*(['"])([^'"\n]+)\1/g,
  ];
  for (const re of listenPatterns) {
    while ((m = re.exec(codeSafe)) !== null) {
      const name = normalizeEventName(m[2]);
      if (name) listens.add(name);
    }
  }

  if (emits.size === 0 && listens.size === 0) return null;

  return {
    ...(emits.size > 0 ? { emits: Array.from(emits).slice(0, 16) } : {}),
    ...(listens.size > 0 ? { listens: Array.from(listens).slice(0, 16) } : {}),
  };
}

/**
 * Match emitted custom event names to listener modules across files.
 */
export function resolveEventBusEdges(mesoNodes) {
  const listenersByEvent = new Map();
  for (const node of mesoNodes ?? []) {
    for (const ev of node.eventBus?.listens ?? []) {
      const key = ev.toLowerCase();
      if (!listenersByEvent.has(key)) listenersByEvent.set(key, []);
      listenersByEvent.get(key).push(node);
    }
  }

  const seen = new Set();
  const uniqueEvents = new Set();
  const links = [];

  for (const src of mesoNodes ?? []) {
    for (const ev of src.eventBus?.emits ?? []) {
      if (links.length >= 40) break;
      const targets = listenersByEvent.get(ev.toLowerCase()) ?? [];
      for (const dst of targets) {
        if (dst.id === src.id) continue;
        const k = `${src.id}->${dst.id}::${ev.toLowerCase()}`;
        if (seen.has(k)) continue;
        seen.add(k);
        uniqueEvents.add(ev);
        links.push({
          sourceNodeId: src.id,
          targetNodeId: dst.id,
          sourceClusterId: src.clusterId,
          targetClusterId: dst.clusterId,
          eventName: ev,
        });
        if (links.length >= 40) break;
      }
    }
  }

  return {
    links,
    summary:
      links.length > 0
        ? {
            totalEventLinks: links.length,
            uniqueEvents: Array.from(uniqueEvents).sort((a, b) => a.localeCompare(b)).slice(0, 16),
            links: links.slice(0, 20),
          }
        : undefined,
  };
}

/**
 * Compute deterministic 90-day Git Churn x Complexity x Coupling x Untested hotspot scores.
 */
export function computeChurnHotspots(mesoNodes, fileEdges, churnByRelLower, isTestPathFn) {
  const hotspotsByNodeId = new Map();
  if (!churnByRelLower || churnByRelLower.size === 0) {
    return { hotspotsByNodeId, summary: undefined };
  }

  const degree = new Map();
  for (const e of fileEdges ?? []) {
    if (!e?.source || !e?.target) continue;
    degree.set(e.source, (degree.get(e.source) ?? 0) + 1);
    degree.set(e.target, (degree.get(e.target) ?? 0) + 1);
  }

  const items = [];
  let criticalCount = 0;

  for (const node of mesoNodes ?? []) {
    const rel = String(node.filePath || '').replace(/\\/g, '/').toLowerCase();
    if (isTestPathFn && isTestPathFn(node.filePath, node)) continue;
    const churn = churnByRelLower.get(rel);
    if (!churn || churn.commits90d < 2) continue;

    const loc = Math.max(10, Number(node.lineCount ?? 10));
    const deg = degree.get(node.id) ?? 0;
    const freqPart = Math.min(45, Math.log2(churn.commits90d + 1) * 14);
    const sizePart = Math.min(30, Math.log2(loc / 10) * 6.5);
    const degPart = Math.min(15, deg * 1.5);
    const untested = !(
      node.testCoverage &&
      (node.testCoverage.directTests > 0 || node.testCoverage.transitiveTests > 0)
    );
    const score = Math.min(100, Math.round((freqPart + sizePart + degPart) * (untested ? 1.18 : 1.0)));
    if (score < 45) continue;

    const level = score >= 70 ? 'critical' : 'elevated';
    if (level === 'critical') criticalCount += 1;

    hotspotsByNodeId.set(node.id, {
      commits90d: churn.commits90d,
      linesChanged90d: churn.linesChanged90d,
      score,
      level,
    });
    items.push({
      nodeId: node.id,
      name: node.name ?? node.id,
      filePath: node.filePath ?? '',
      clusterId: node.clusterId ?? '',
      commits90d: churn.commits90d,
      linesChanged90d: churn.linesChanged90d,
      score,
      level,
      untested,
    });
  }

  items.sort((a, b) => b.score - a.score || b.commits90d - a.commits90d || a.name.localeCompare(b.name));

  // Calibrate 'critical' to top quartile (min score 70) or absolute >= 88 so active repos
  // highlight their hottest ~25% rather than saturating every modified file.
  const topQuartileCutoff =
    items.length >= 4 ? items[Math.max(0, Math.floor(items.length * 0.25) - 1)].score : 70;
  const critThreshold = Math.max(70, Math.min(88, topQuartileCutoff));
  criticalCount = 0;
  for (const item of items) {
    const level = item.score >= critThreshold ? 'critical' : 'elevated';
    item.level = level;
    if (level === 'critical') criticalCount += 1;
    const hs = hotspotsByNodeId.get(item.nodeId);
    if (hs) hs.level = level;
  }

  return {
    hotspotsByNodeId,
    summary:
      items.length > 0
        ? {
            windowDays: 90,
            totalHotspots: items.length,
            criticalCount,
            items: items.slice(0, 10),
          }
        : undefined,
  };
}

const IO_PATTERNS = {
  http: {
    typescript: [
      /(?<![.\w])fetch\s*\(/,
      /\baxios(?:\.(?:get|post|put|patch|delete|request|create))?\s*\(/,
      /(?:from|require\s*\()\s*['"](?:node:)?https?['"]/,
      /\bnew\s+(?:XMLHttpRequest|WebSocket)\b/,
      /\bWebSocketServer\b/,
      /\bexpress\s*\(/,
      /\b(?:http|https)\.createServer\b/,
    ],
    javascript: null, // shares typescript
    python: [
      /\b(?:requests|httpx|aiohttp|urllib\.request)\.(?:get|post|put|patch|delete|request|urlopen|Session|Client|AsyncClient)\b/,
      /\bfrom\s+(?:requests|httpx|aiohttp|urllib\.request)\s+import\b/,
      /\bimport\s+(?:requests|httpx|aiohttp)\b/,
      /\bFastAPI\s*\(/,
    ],
    csharp: [
      /\bHttpClient\b/,
      /\b(?:GetAsync|PostAsync|PutAsync|DeleteAsync|SendAsync|GetStringAsync)\s*\(/,
      /\bHttpWebRequest\b/,
    ],
    powershell: [
      /\b(?:Invoke-RestMethod|Invoke-WebRequest)\b/,
    ],
    cpp: [
      /\b(?:FHttpModule|curl_easy_|WinHttp|libcurl|HTTPClient)\b/,
    ],
    rust: [
      /\b(?:reqwest|hyper|ureq|surf|actix_web|axum)::/,
      /\bTcpStream::connect\b/,
    ],
  },
  db: {
    typescript: [
      /\b(?:PrismaClient|mongoose|Sequelize|DataSource|TypeORM|Knex)\b/,
      /(?:from|require\s*\()\s*['"](?:pg|mysql2?|sqlite3|better-sqlite3|mongodb|redis|ioredis|@prisma\/client|drizzle-orm)['"]/,
      /\.(?:query|execute)\s*\(\s*['"`]\s*(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)\b/i,
    ],
    javascript: null,
    python: [
      /\b(?:from|import)\s+(?:sqlite3|psycopg2?|pymysql|sqlalchemy|pymongo|redis)\b/,
      /\b(?:sqlite3|psycopg2?|pymysql|sqlalchemy|pymongo|redis)\./,
      /\bcursor\.execute\s*\(/,
    ],
    csharp: [
      /\b(?:DbContext|SqlConnection|NpgsqlConnection|SqliteConnection|IDbConnection|Dapper|EntityFramework)\b/,
      /\bExecute(?:Reader|NonQuery|Scalar)(?:Async)?\s*\(/,
    ],
    powershell: [
      /\b(?:Invoke-Sqlcmd|SqlConnection|System\.Data\.SqlClient)\b/,
    ],
    cpp: [
      /\b(?:sqlite3_open|sqlite3_exec|sqlite3_prepare|PGconn|MYSQL\s*\*)\b/,
    ],
    rust: [
      /\b(?:sqlx|diesel|rusqlite|tokio_postgres|mongodb|redis)::/,
    ],
  },
  fs: {
    typescript: [
      /(?:from|require\s*\()\s*['"](?:node:)?fs(?:\/promises)?['"]/,
      /\bfs\.(?:readFile|writeFile|appendFile|readdir|mkdir|rm|unlink|stat|access|watch|createReadStream|createWriteStream)(?:Sync)?\s*\(/,
    ],
    javascript: null,
    python: [
      /(?<![.\w])open\s*\([^)\n]*,\s*(?:mode\s*=\s*)?['"][rwaxb+]+['"]/,
      /\bwith\s+open\s*\(/,
      /\.(?:read_text|write_text|read_bytes|write_bytes)\s*\(/,
      /\b(?:os\.(?:remove|unlink|mkdir|makedirs|listdir|walk|rename|replace)|shutil\.(?:copy|move|rmtree))\s*\(/,
    ],
    csharp: [
      /\b(?:File\.(?:Read|Write|Append|Delete|Exists|Open|Copy|Move)\w*|Directory\.(?:GetFiles|GetDirectories|CreateDirectory|Delete|Exists)|StreamReader|StreamWriter|FileStream)\b/,
    ],
    powershell: [
      /\b(?:Get-Content|Set-Content|Add-Content|Out-File|Remove-Item|New-Item|Copy-Item|Move-Item|Test-Path|Get-ChildItem)\b/,
    ],
    cpp: [
      /\b(?:std::(?:ifstream|ofstream|fstream|filesystem)|fopen)\b/,
    ],
    rust: [
      /\b(?:std::fs|tokio::fs|File::open|File::create)\b/,
    ],
  },
  process: {
    typescript: [
      /(?:from|require\s*\()\s*['"](?:node:)?child_process['"]/,
      /\b(?:execFile|execFileSync|execSync|spawnSync|spawn|fork)\s*\(/,
      /(?<![.\w])exec\s*\(/,
    ],
    javascript: null,
    python: [
      /\b(?:from|import)\s+subprocess\b/,
      /\b(?:subprocess\.(?:run|Popen|call|check_output|check_call)|os\.system|os\.popen|asyncio\.create_subprocess_)\b/,
    ],
    csharp: [
      /\b(?:System\.Diagnostics\.Process|Process\.Start|ProcessStartInfo)\b/,
    ],
    powershell: [
      /\b(?:Start-Process|Invoke-Command|Invoke-Expression)\b/,
    ],
    cpp: [
      /\b(?:popen|CreateProcess|execve)\b/,
      /(?<![.\w:])system\s*\(/,
    ],
    rust: [
      /\b(?:std::process::Command|tokio::process::Command)\b/,
    ],
  },
  auth: {
    typescript: [
      /(?:from|require\s*\()\s*['"](?:jsonwebtoken|jose|bcrypt|bcryptjs|argon2|passport|next-auth|@auth\/[^'"]*|firebase-admin\/auth|@clerk\/[^'"]*|@supabase\/auth[^'"]*)['"]/,
      /\b(?:jwt\.(?:sign|verify)|bcrypt\.(?:hash|compare)|argon2\.(?:hash|verify)|createHmac|timingSafeEqual|OAuth2Client|getServerSession|verifyToken|verifyIdToken)\b/,
      /['"](?:Authorization|x-api-key)['"]|\bBearer\s+\$\{/,
    ],
    javascript: null,
    python: [
      /\b(?:from|import)\s+(?:jwt|jose|passlib|bcrypt|argon2|authlib|hmac)\b/,
      /\b(?:hmac\.compare_digest|OAuth2PasswordBearer|verify_token)\b/,
      /['"](?:Authorization|x-api-key)['"]/,
    ],
    csharp: [
      /\b(?:JwtSecurityToken|ClaimsPrincipal|UserManager|SignInManager|AuthorizeAttribute|TokenValidationParameters|VaultSharp)\b/,
      /\[\s*Authorize(?:\s*\(|[\s\]])/,
    ],
    powershell: [
      /\b(?:Get-Credential|ConvertTo-SecureString|PSCredential)\b/,
      /['"](?:Authorization|x-api-key)['"]|\bBearer\s+\$/,
    ],
    cpp: [
      /\b(?:HMAC|EVP_PKEY|SSL_CTX|X509_verify|VerifyToken)\b/,
    ],
    rust: [
      /\b(?:jsonwebtoken|argon2|bcrypt|oauth2|hmac|ring::hmac)::/,
    ],
  },
};

const EXTERNAL_IO_KINDS = ['http', 'db', 'fs', 'process', 'auth'];

/**
 * Detect external I/O boundary tags for a single source file.
 * @param {string} content Raw file content
 * @param {string} language Normalized language id
 * @returns {Array<'http' | 'db' | 'fs' | 'process' | 'auth'>}
 */
export function detectExternalIoSeams(content, language = '', preStripped = null) {
  if (!content) return [];
  const langKey = String(language || '').toLowerCase() === 'javascript'
    ? 'typescript'
    : String(language || '').toLowerCase();
  const stripped = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, langKey);
  if (!stripped) return [];

  const found = [];
  for (const kind of EXTERNAL_IO_KINDS) {
    const table = IO_PATTERNS[kind];
    const patterns = table[langKey] ?? table.typescript;
    if (patterns && patterns.some((re) => re.test(stripped))) {
      found.push(kind);
    }
  }
  return found;
}

function normalizeEndpoint(raw) {
  if (!raw) return null;
  let cleaned = String(raw).trim().replace(/\$\{[^}]+\}/g, '{param}');
  const qIdx = cleaned.indexOf('?');
  if (qIdx !== -1) cleaned = cleaned.slice(0, qIdx);
  if (
    cleaned.startsWith('/') ||
    /^https?:\/\//i.test(cleaned) ||
    /^wss?:\/\//i.test(cleaned)
  ) {
    // Drop bare single slash or trailing punctuation artifacts
    if (cleaned === '/') return null;
    return cleaned.slice(0, 96);
  }
  return null;
}

function deriveFileRouteLabel(posixPath) {
  // Ignore tests, mocks, helpers, components, hooks, utils, and backend non-UI directories
  if (
    /(?:^|\/)(?:__tests__|tests?|mocks?|fixtures?|test-helpers?|components?|hooks?|utils?|lib|agents?|server|backend|workers?)\//i.test(
      posixPath
    ) ||
    /(?:\.test|\.spec|\.stories|mock|fixture)\.[jt]sx?$/i.test(posixPath)
  ) {
    return null;
  }

  const nextAppMatch = posixPath.match(/(?:^|\/)app\/(.+?)\/page\.[jt]sx?$/i);
  if (nextAppMatch) {
    const seg = nextAppMatch[1].replace(/^\(|\)$/g, '').replace(/\/+/g, '/');
    return `/${seg}`;
  }
  if (/(?:^|\/)app\/page\.[jt]sx?$/i.test(posixPath)) return '/';

  const pagesMatch = posixPath.match(/(?:^|\/)pages\/(?!_app|_document|api\/)(.+?)\.[jt]sx$/i);
  if (pagesMatch) {
    const raw = pagesMatch[1].replace(/\/index$/i, '');
    return raw === 'index' || !raw ? '/' : `/${raw}`;
  }

  const routesMatch = posixPath.match(/(?:^|\/)routes\/([^/]+?)\.[jt]sx?$/i);
  if (routesMatch) {
    const raw = routesMatch[1].replace(/^\+/, '');
    return raw === 'index' ? '/' : `/${raw}`;
  }

  if (/(?:^|\/)App\.[jt]sx$/i.test(posixPath)) return 'App Shell';

  const base = posixPath.split('/').pop() ?? posixPath;
  if (/(?:Page|Screen|Surface)\.[jt]sx$/i.test(base)) {
    return base.replace(/\.[jt]sx$/i, '');
  }
  return null;
}

/**
 * Detect deterministic web frontend seams (routes/screens, client state owners,
 * and outgoing API/RPC calls) for TypeScript/JavaScript source files.
 *
 * @param {string} content Raw file content
 * @param {string} filePath Repo-relative file path
 * @param {string} language Normalized language id
 * @returns {{ roles: string[], routes?: string[], stateStores?: string[], apiEndpoints?: string[] } | null}
 */
export function detectFrontendSeams(content, filePath = '', language = '', preStripped = null) {
  const lang = String(language || '').toLowerCase();
  if (!content || (lang !== 'typescript' && lang !== 'javascript')) return null;

  const stripped = preStripped?.codeSafe ?? stripCommentsForSeamScan(content, lang);
  if (!stripped) return null;

  const posixPath = String(filePath || '').replace(/\\/g, '/');
  const isJsx = /\.[jt]sx$/i.test(posixPath);
  const roles = [];
  const routeSet = new Set();
  const stateSet = new Set();
  const endpointSet = new Set();

  // 1. Routes / Screens
  const fileRoute = deriveFileRouteLabel(posixPath);
  if (fileRoute) routeSet.add(fileRoute);

  const jsxRouteRe = /<Route\b[^>]*\bpath\s*=\s*(['"])([^'"\n]+)\1/g;
  let m;
  while ((m = jsxRouteRe.exec(stripped)) !== null) {
    if (m[2].trim()) routeSet.add(m[2].trim());
  }

  if (/\b(?:create(?:Browser|Hash|Memory)Router|useRoutes)\b/.test(stripped)) {
    const objRouteRe = /\bpath\s*:\s*(['"])(\/[^'"\n]*)\1/g;
    while ((m = objRouteRe.exec(stripped)) !== null) {
      if (m[2].trim()) routeSet.add(m[2].trim());
    }
  }

  if (routeSet.size > 0) roles.push('route');

  // 2. Client State Owners
  const hasZustandImport = /(?:from|require\s*\()\s*['"]zustand(?:\/[^'"]*)?['"]/.test(stripped);
  if (hasZustandImport && /\bcreate(?:Store)?\s*(?:<[^>]+>)?\s*\(/.test(stripped)) {
    stateSet.add('zustand');
  }
  if (/\bcreateContext\s*(?:<[^>]+>)?\s*\(/.test(stripped)) {
    stateSet.add('context');
  }
  if (/\b(?:createSlice|configureStore)\s*\(/.test(stripped)) {
    stateSet.add('redux');
  }
  if (/\bdefineStore\s*\(/.test(stripped)) {
    stateSet.add('pinia');
  }
  if (/\bmakeAutoObservable\s*\(/.test(stripped)) {
    stateSet.add('mobx');
  }
  const hasAtomImport = /(?:from|require\s*\()\s*['"](?:jotai|recoil)['"]/.test(stripped);
  if (hasAtomImport && /\batom\s*\(/.test(stripped)) {
    stateSet.add('atoms');
  }
  if (isJsx) {
    const localStateMatches = stripped.match(/\buse(?:State|Reducer)\b/g);
    if (localStateMatches && localStateMatches.length >= 5) {
      stateSet.add('react-state');
    }
  }

  if (stateSet.size > 0) roles.push('state');

  // 3. Outgoing API / RPC Calls
  const apiCallRe =
    /(?<![.\w])(?:fetch|apiGet|apiPost|apiPut|apiPatch|apiDelete|apiRequest)\s*(?:<[^>]+>)?\s*\(\s*(['"`])([^'"`\n]+)\1/g;
  while ((m = apiCallRe.exec(stripped)) !== null) {
    const ep = normalizeEndpoint(m[2]);
    if (ep) endpointSet.add(ep);
  }

  const axiosRe =
    /\baxios(?:\.(?:get|post|put|patch|delete|request))?\s*(?:<[^>]+>)?\s*\(\s*(['"`])([^'"`\n]+)\1/g;
  while ((m = axiosRe.exec(stripped)) !== null) {
    const ep = normalizeEndpoint(m[2]);
    if (ep) endpointSet.add(ep);
  }

  let hasExplicitWsUrl = false;
  const socketRe = /\bnew\s+(?:EventSource|WebSocket)\s*\(\s*(['"`])([^'"`\n]+)\1/g;
  while ((m = socketRe.exec(stripped)) !== null) {
    const ep = normalizeEndpoint(m[2]);
    if (ep) {
      endpointSet.add(ep);
      if (/^wss?:\/\//i.test(ep)) hasExplicitWsUrl = true;
    }
  }
  if (!hasExplicitWsUrl && /\bnew\s+WebSocket\s*\(/.test(stripped)) {
    endpointSet.add('ws://...');
  }

  const trpcRe = /\btrpc\.([A-Za-z0-9_.]+)\.use(?:Query|Mutation)\b/g;
  while ((m = trpcRe.exec(stripped)) !== null) {
    endpointSet.add(`trpc:${m[1]}`);
  }

  if (endpointSet.size > 0) roles.push('api_client');

  if (roles.length === 0) return null;

  const routes = Array.from(routeSet).slice(0, 8);
  const stateStores = Array.from(stateSet);
  const apiEndpoints = Array.from(endpointSet).slice(0, 12);

  return {
    roles,
    ...(routes.length > 0 ? { routes } : {}),
    ...(stateStores.length > 0 ? { stateStores } : {}),
    ...(apiEndpoints.length > 0 ? { apiEndpoints } : {}),
  };
}

/**
 * Compute deterministic 1-hop direct & 2-hop transitive test-to-production coverage
 * and external I/O totals across the repository graph.
 *
 * @param {Array<any>} mesoNodes
 * @param {Array<{source: string, target: string}>} fileEdges
 * @param {Array<{source: string, target: string}>} mesoEdges
 * @param {(filePath: string, node: any) => boolean} isTestPathFn
 * @returns {{ coverageByNodeId: Map<string, any>, summary: any }}
 */
export function computeSeamAndCoverageSummary(
  mesoNodes,
  fileEdges,
  mesoEdges,
  isTestPathFn
) {
  const nodeById = new Map();
  const testNodeIds = new Set();
  const prodNodeIds = new Set();

  const externalIoCounts = {};
  let externalIoNodeCount = 0;

  for (const node of mesoNodes ?? []) {
    nodeById.set(node.id, node);
    const isTest = Boolean(isTestPathFn ? isTestPathFn(node.filePath, node) : false);
    if (isTest) {
      testNodeIds.add(node.id);
    } else {
      prodNodeIds.add(node.id);
    }
    const ios = Array.isArray(node.externalIo) ? node.externalIo : [];
    if (ios.length > 0) {
      externalIoNodeCount += 1;
      for (const tag of ios) {
        externalIoCounts[tag] = (externalIoCounts[tag] ?? 0) + 1;
      }
    }
  }

  const edges =
    Array.isArray(fileEdges) && fileEdges.length > 0
      ? fileEdges
      : Array.isArray(mesoEdges)
        ? mesoEdges
        : [];

  const outgoingByNode = new Map();
  const prodIncomingByNode = new Map();
  const prodOutgoingByNode = new Map();

  for (const e of edges) {
    if (!e?.source || !e?.target || e.source === e.target) continue;
    if (!nodeById.has(e.source) || !nodeById.has(e.target)) continue;

    let out = outgoingByNode.get(e.source);
    if (!out) {
      out = new Set();
      outgoingByNode.set(e.source, out);
    }
    out.add(e.target);

    if (prodNodeIds.has(e.source) && prodNodeIds.has(e.target)) {
      let inc = prodIncomingByNode.get(e.target);
      if (!inc) {
        inc = new Set();
        prodIncomingByNode.set(e.target, inc);
      }
      inc.add(e.source);

      let pout = prodOutgoingByNode.get(e.source);
      if (!pout) {
        pout = new Set();
        prodOutgoingByNode.set(e.source, pout);
      }
      pout.add(e.target);
    }
  }

  const directTestsByProd = new Map();
  const transitiveTestsByProd = new Map();

  for (const testId of testNodeIds) {
    const hop1 = outgoingByNode.get(testId);
    if (!hop1) continue;

    const directProd = [];
    for (const targetId of hop1) {
      if (!prodNodeIds.has(targetId)) continue;
      directProd.push(targetId);
      let set = directTestsByProd.get(targetId);
      if (!set) {
        set = new Set();
        directTestsByProd.set(targetId, set);
      }
      set.add(testId);
    }

    for (const midId of directProd) {
      const hop2 = outgoingByNode.get(midId);
      if (!hop2) continue;
      for (const target2Id of hop2) {
        if (!prodNodeIds.has(target2Id) || target2Id === midId) continue;
        if (directTestsByProd.get(target2Id)?.has(testId)) continue;
        let set = transitiveTestsByProd.get(target2Id);
        if (!set) {
          set = new Set();
          transitiveTestsByProd.set(target2Id, set);
        }
        set.add(testId);
      }
    }
  }

  const coverageByNodeId = new Map();
  const untestedFoundations = [];
  let testedProdFiles = 0;
  let directlyTestedProdFiles = 0;

  for (const prodId of prodNodeIds) {
    const node = nodeById.get(prodId);
    const directSet = directTestsByProd.get(prodId);
    const transitiveSet = transitiveTestsByProd.get(prodId);
    const directTests = directSet ? directSet.size : 0;
    const transitiveTests = transitiveSet ? transitiveSet.size : 0;
    const prodInDegree = prodIncomingByNode.get(prodId)?.size ?? 0;

    if (directTests > 0) directlyTestedProdFiles += 1;
    if (directTests > 0 || transitiveTests > 0) testedProdFiles += 1;

    const isHighFanInUntested =
      prodInDegree >= 3 && directTests === 0 && transitiveTests === 0;

    if (directTests > 0 || transitiveTests > 0 || prodInDegree > 0) {
      const allTestIds = [...(directSet ?? []), ...(transitiveSet ?? [])];
      const testNames = allTestIds
        .map((id) => nodeById.get(id)?.name ?? id)
        .sort((a, b) => a.localeCompare(b))
        .slice(0, 6);

      const info = {
        directTests,
        transitiveTests,
        testNames,
        prodInDegree,
        ...(isHighFanInUntested ? { isHighFanInUntested: true } : {}),
      };
      coverageByNodeId.set(prodId, info);

      if (isHighFanInUntested) {
        untestedFoundations.push({
          nodeId: prodId,
          name: node?.name ?? prodId,
          filePath: node?.filePath ?? '',
          clusterId: node?.clusterId ?? '',
          prodInDegree,
        });
      }
    }
  }

  untestedFoundations.sort(
    (a, b) => b.prodInDegree - a.prodInDegree || a.name.localeCompare(b.name)
  );

  // Aggregate deterministic Web Frontend seams across non-test modules
  let totalFrontendNodes = 0;
  let routeCount = 0;
  let stateOwnerCount = 0;
  let apiClientCount = 0;
  const uniqueEndpointSet = new Set();
  const stateOwners = [];
  const routeEntries = [];

  for (const prodId of prodNodeIds) {
    const node = nodeById.get(prodId);
    const fsInfo = node?.frontendSeam;
    if (!fsInfo || !Array.isArray(fsInfo.roles) || fsInfo.roles.length === 0) continue;
    totalFrontendNodes += 1;
    if (fsInfo.roles.includes('route')) {
      routeCount += 1;
      routeEntries.push({
        nodeId: prodId,
        name: node?.name ?? prodId,
        filePath: node?.filePath ?? '',
        clusterId: node?.clusterId ?? '',
        routes: Array.isArray(fsInfo.routes) ? fsInfo.routes : [],
      });
    }
    if (fsInfo.roles.includes('state')) {
      stateOwnerCount += 1;
      stateOwners.push({
        nodeId: prodId,
        name: node?.name ?? prodId,
        filePath: node?.filePath ?? '',
        clusterId: node?.clusterId ?? '',
        stores: Array.isArray(fsInfo.stateStores) ? fsInfo.stateStores : [],
      });
    }
    if (fsInfo.roles.includes('api_client')) {
      apiClientCount += 1;
      for (const ep of fsInfo.apiEndpoints ?? []) {
        uniqueEndpointSet.add(ep);
      }
    }
  }

  stateOwners.sort((a, b) => a.name.localeCompare(b.name));
  routeEntries.sort((a, b) => a.name.localeCompare(b.name));
  const uniqueApiEndpoints = Array.from(uniqueEndpointSet)
    .sort((a, b) => a.localeCompare(b))
    .slice(0, 15);

  const frontend =
    totalFrontendNodes > 0
      ? {
          totalFrontendNodes,
          routeCount,
          stateOwnerCount,
          apiClientCount,
          uniqueApiEndpoints,
          stateOwners: stateOwners.slice(0, 8),
          routeEntries: routeEntries.slice(0, 8),
        }
      : undefined;

  // Aggregate Database Seams across non-test modules
  let totalDbNodes = 0;
  let schemaCount = 0;
  let migrationCount = 0;
  let queryOwnerCount = 0;
  const dbTablesSet = new Set();
  const dbOwners = [];

  // Aggregate Auth / Trust Boundaries across non-test modules
  let totalAuthNodes = 0;
  let guardCount = 0;
  let tokenSessionCount = 0;
  let rbacCount = 0;
  let secretVaultCount = 0;
  const authBoundaries = [];

  // Compute deterministic Architectural Smells across non-test modules
  const smellsByNodeId = new Map();
  let godModuleCount = 0;
  let passThroughCount = 0;
  let boundaryLeakCount = 0;
  const smellItems = [];

  for (const prodId of prodNodeIds) {
    const node = nodeById.get(prodId);
    if (!node) continue;

    // DB
    const db = node.dbSeam;
    if (db && Array.isArray(db.roles) && db.roles.length > 0) {
      totalDbNodes += 1;
      if (db.roles.includes('schema')) schemaCount += 1;
      if (db.roles.includes('migration')) migrationCount += 1;
      if (db.roles.includes('query_owner')) queryOwnerCount += 1;
      for (const t of db.tables ?? []) dbTablesSet.add(t);
      dbOwners.push({
        nodeId: prodId,
        name: node.name ?? prodId,
        filePath: node.filePath ?? '',
        clusterId: node.clusterId ?? '',
        roles: db.roles,
        tables: db.tables ?? [],
      });
    }

    // Auth
    const auth = node.authSeam;
    if (auth && Array.isArray(auth.roles) && auth.roles.length > 0) {
      totalAuthNodes += 1;
      if (auth.roles.includes('guard')) guardCount += 1;
      if (auth.roles.includes('token_session')) tokenSessionCount += 1;
      if (auth.roles.includes('rbac')) rbacCount += 1;
      if (auth.roles.includes('secret_vault')) secretVaultCount += 1;
      authBoundaries.push({
        nodeId: prodId,
        name: node.name ?? prodId,
        filePath: node.filePath ?? '',
        clusterId: node.clusterId ?? '',
        roles: auth.roles,
        mechanisms: auth.mechanisms ?? [],
      });
    }

    // Smells
    const loc = Number(node.lineCount ?? 0);
    const inDeg = prodIncomingByNode.get(prodId)?.size ?? 0;
    const outDeg = prodOutgoingByNode.get(prodId)?.size ?? 0;
    const deg = inDeg + outDeg;
    const exportCount = Array.isArray(node.contractJson?.exports)
      ? node.contractJson.exports.length
      : 0;
    const nodeSmells = [];

    if (loc >= 500 && (deg >= 10 || exportCount >= 15)) {
      nodeSmells.push('god_module');
      godModuleCount += 1;
    }
    if (
      loc > 0 &&
      loc <= 80 &&
      inDeg >= 2 &&
      outDeg >= 2 &&
      node.kind !== 'contract' &&
      !/^(?:index\.[jt]sx?|__init__\.py|mod\.rs)$/i.test(String(node.name || ''))
    ) {
      nodeSmells.push('pass_through');
      passThroughCount += 1;
    }
    if (
      classifyMesoTier(node) === 'core' &&
      (node.externalIo ?? []).some((t) => t === 'http' || t === 'db' || t === 'process')
    ) {
      nodeSmells.push('boundary_leak');
      boundaryLeakCount += 1;
    }

    if (nodeSmells.length > 0) {
      smellsByNodeId.set(prodId, nodeSmells);
      smellItems.push({
        nodeId: prodId,
        name: node.name ?? prodId,
        filePath: node.filePath ?? '',
        clusterId: node.clusterId ?? '',
        smells: nodeSmells,
        lineCount: loc,
        degree: deg,
      });
    }
  }

  dbOwners.sort(
    (a, b) => b.tables.length - a.tables.length || a.name.localeCompare(b.name)
  );
  authBoundaries.sort(
    (a, b) => b.roles.length - a.roles.length || a.name.localeCompare(b.name)
  );
  smellItems.sort(
    (a, b) =>
      b.smells.length - a.smells.length ||
      b.degree - a.degree ||
      b.lineCount - a.lineCount ||
      a.name.localeCompare(b.name)
  );

  const database =
    totalDbNodes > 0
      ? {
          totalDbNodes,
          schemaCount,
          migrationCount,
          queryOwnerCount,
          tables: Array.from(dbTablesSet).sort((a, b) => a.localeCompare(b)).slice(0, 18),
          owners: dbOwners.slice(0, 8),
        }
      : undefined;

  const auth =
    totalAuthNodes > 0
      ? {
          totalAuthNodes,
          guardCount,
          tokenSessionCount,
          rbacCount,
          secretVaultCount,
          boundaries: authBoundaries.slice(0, 8),
        }
      : undefined;

  const smells =
    smellItems.length > 0
      ? {
          totalSmellNodes: smellItems.length,
          godModuleCount,
          passThroughCount,
          boundaryLeakCount,
          items: smellItems.slice(0, 10),
        }
      : undefined;

  return {
    coverageByNodeId,
    smellsByNodeId,
    summary: {
      externalIoCounts,
      externalIoNodeCount,
      totalTestFiles: testNodeIds.size,
      totalProdFiles: prodNodeIds.size,
      testedProdFiles,
      directlyTestedProdFiles,
      untestedHighFanInCount: untestedFoundations.length,
      untestedFoundations: untestedFoundations.slice(0, 10),
      ...(frontend ? { frontend } : {}),
      ...(database ? { database } : {}),
      ...(auth ? { auth } : {}),
      ...(smells ? { smells } : {}),
    },
  };
}
