"""
Bootstrap do frontend - cria HTML, CSS e JS do CRM.
Rode na raiz do projeto: python criar_frontend.py
"""

from pathlib import Path


LOGIN_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Entrar - CRM</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body class="auth-body">
  <form class="auth-card" method="post" action="/login">
    <div class="auth-logo">CRM</div>
    <h1>Acessar painel</h1>
    <p class="auth-sub">Gestao de leads e oportunidades</p>
    <label>Usuario
      <input type="text" name="usuario" required autofocus autocomplete="username">
    </label>
    <label>Senha
      <input type="password" name="senha" required autocomplete="current-password">
    </label>
    <button type="submit" class="btn btn-primary">Entrar</button>
    <p class="auth-erro" id="erro">Usuario ou senha invalidos.</p>
  </form>
  <script>
    if (new URLSearchParams(location.search).has('erro')) {
      document.getElementById('erro').style.display = 'block';
    }
  </script>
</body>
</html>
"""


CAPTURA_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Fale com a gente</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body class="auth-body">
  <form class="auth-card form-wide" id="form-captura">
    <div class="auth-logo">CRM</div>
    <h1>Quero receber uma proposta</h1>
    <p class="auth-sub">Preencha os dados e nosso time entra em contato.</p>

    <label>Nome completo *
      <input type="text" name="nome" required minlength="2" maxlength="120">
    </label>
    <label>Empresa
      <input type="text" name="empresa" maxlength="120">
    </label>
    <label>E-mail
      <input type="email" name="email" maxlength="160">
    </label>
    <label>Telefone / WhatsApp
      <input type="tel" name="telefone" placeholder="(44) 99999-9999">
    </label>
    <label>Faixa de investimento
      <input type="number" name="valor_estimado" min="0" step="100" value="0">
    </label>
    <label>Como podemos ajudar?
      <textarea name="observacoes" rows="3" maxlength="2000"></textarea>
    </label>

    <input type="hidden" name="utm_source" id="utm_source">

    <button type="submit" class="btn btn-primary">Enviar</button>
    <p class="auth-erro" id="msg-erro"></p>
    <p class="auth-ok" id="msg-ok">Recebemos seus dados. Em breve entraremos em contato.</p>
  </form>

  <script>
    var params = new URLSearchParams(location.search);
    document.getElementById('utm_source').value = params.get('utm_source') || 'site';

    document.getElementById('form-captura').addEventListener('submit', async function (e) {
      e.preventDefault();
      var form = e.target;
      var btn = form.querySelector('button');
      var dados = Object.fromEntries(new FormData(form).entries());
      dados.valor_estimado = Number(dados.valor_estimado || 0);
      if (!dados.email) delete dados.email;
      if (!dados.telefone) delete dados.telefone;

      btn.disabled = true;
      btn.textContent = 'Enviando...';
      try {
        var r = await fetch('/api/captura', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(dados)
        });
        if (!r.ok) throw new Error((await r.json()).detail || 'Erro ao enviar');
        form.reset();
        document.getElementById('msg-ok').style.display = 'block';
      } catch (err) {
        var el = document.getElementById('msg-erro');
        el.textContent = typeof err.message === 'string' ? err.message : 'Verifique os dados.';
        el.style.display = 'block';
      } finally {
        btn.disabled = false;
        btn.textContent = 'Enviar';
      }
    });
  </script>
</body>
</html>
"""


INDEX_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>CRM - Funil de Vendas</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="topbar">
    <div class="brand">CRM<span>Funil de Vendas</span></div>
    <div class="kpis" id="kpis"></div>
    <div class="topbar-actions">
      <button class="btn btn-primary" id="btn-novo">+ Novo Lead</button>
      <a class="btn btn-ghost" href="/captura" target="_blank">Formulario publico</a>
      <a class="btn btn-ghost" href="/logout">Sair</a>
    </div>
  </header>

  <main class="board" id="board"></main>

  <div class="modal-overlay" id="modal">
    <div class="modal">
      <div class="modal-head">
        <h2 id="modal-title">Novo Lead</h2>
        <button class="icon-btn" id="modal-close">&times;</button>
      </div>
      <form id="form-lead" class="modal-body">
        <input type="hidden" id="lead-id">
        <label>Nome *<input type="text" id="f-nome" required maxlength="120"></label>
        <label>Empresa<input type="text" id="f-empresa" maxlength="120"></label>
        <div class="grid-2">
          <label>E-mail<input type="email" id="f-email" maxlength="160"></label>
          <label>Telefone<input type="tel" id="f-telefone" maxlength="40"></label>
        </div>
        <div class="grid-2">
          <label>Valor estimado (R$)<input type="number" id="f-valor" min="0" step="100" value="0"></label>
          <label>Etapa<select id="f-etapa"></select></label>
        </div>
        <label>Observacoes<textarea id="f-obs" rows="3" maxlength="2000"></textarea></label>
        <div class="modal-foot">
          <button type="button" class="btn btn-danger" id="btn-excluir" style="display:none">Excluir</button>
          <div class="spacer"></div>
          <button type="button" class="btn btn-ghost" id="btn-cancelar">Cancelar</button>
          <button type="submit" class="btn btn-primary">Salvar</button>
        </div>
      </form>
    </div>
  </div>

  <script src="/static/app.js"></script>
</body>
</html>
"""


STYLE_CSS = """:root {
  --bg: #0f1420;
  --surface: #171d2c;
  --surface-2: #1f2637;
  --border: #2a3247;
  --text: #e8ecf4;
  --muted: #8b95ab;
  --primary: #3b82f6;
  --primary-dark: #2563eb;
  --success: #10b981;
  --danger: #ef4444;
  --radius: 12px;
  --shadow: 0 8px 24px rgba(0, 0, 0, .35);
}

* { box-sizing: border-box; margin: 0; padding: 0; }

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
  background: var(--bg);
  color: var(--text);
  min-height: 100vh;
  -webkit-font-smoothing: antialiased;
}

.auth-body {
  display: grid;
  place-items: center;
  padding: 24px;
  background: radial-gradient(circle at 20% 10%, #1b2540 0%, var(--bg) 55%);
}

.auth-card {
  width: 100%;
  max-width: 380px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 32px;
  box-shadow: var(--shadow);
}

.auth-card.form-wide { max-width: 480px; max-height: 90vh; overflow-y: auto; }

.auth-logo {
  display: inline-block;
  background: linear-gradient(135deg, #3b82f6, #8b5cf6);
  color: #fff;
  font-weight: 800;
  letter-spacing: .5px;
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 13px;
  margin-bottom: 18px;
}

.auth-card h1 { font-size: 22px; margin-bottom: 4px; }
.auth-sub { color: var(--muted); font-size: 13px; margin-bottom: 22px; }

label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 14px;
  text-transform: uppercase;
  letter-spacing: .4px;
}

input, select, textarea {
  width: 100%;
  margin-top: 6px;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 11px 12px;
  color: var(--text);
  font-size: 14px;
  font-family: inherit;
  transition: border-color .15s, box-shadow .15s;
}

input:focus, select:focus, textarea:focus {
  outline: none;
  border-color: var(--primary);
  box-shadow: 0 0 0 3px rgba(59, 130, 246, .18);
}

textarea { resize: vertical; }

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid transparent;
  border-radius: 8px;
  padding: 10px 16px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: background .15s, border-color .15s, transform .1s;
  white-space: nowrap;
}

.btn:active { transform: translateY(1px); }
.btn-primary { background: var(--primary); color: #fff; }
.btn-primary:hover { background: var(--primary-dark); }
.btn-ghost { background: transparent; border-color: var(--border); color: var(--muted); }
.btn-ghost:hover { border-color: var(--muted); color: var(--text); }
.btn-danger { background: transparent; border-color: var(--danger); color: var(--danger); }
.btn-danger:hover { background: rgba(239, 68, 68, .12); }

.auth-erro, .auth-ok {
  display: none;
  font-size: 13px;
  margin-top: 14px;
  padding: 10px;
  border-radius: 8px;
}
.auth-erro { background: rgba(239,68,68,.12); color: #fca5a5; }
.auth-ok { background: rgba(16,185,129,.12); color: #6ee7b7; }

.topbar {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 14px 24px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 50;
  flex-wrap: wrap;
}

.brand { font-size: 16px; font-weight: 800; display: flex; flex-direction: column; }
.brand span { font-size: 10px; font-weight: 500; color: var(--muted); letter-spacing: .8px; text-transform: uppercase; }

.kpis { display: flex; gap: 20px; flex: 1; flex-wrap: wrap; }

.kpi { display: flex; flex-direction: column; }
.kpi-label { font-size: 10px; color: var(--muted); text-transform: uppercase; letter-spacing: .6px; }
.kpi-value { font-size: 17px; font-weight: 700; }

.topbar-actions { display: flex; gap: 8px; }

.board {
  display: flex;
  gap: 14px;
  padding: 20px;
  overflow-x: auto;
  align-items: flex-start;
  height: calc(100vh - 70px);
}

.col {
  flex: 0 0 300px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  display: flex;
  flex-direction: column;
  max-height: 100%;
}

.col-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--border);
}

.col-dot { width: 8px; height: 8px; border-radius: 50%; }
.col-title { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .5px; flex: 1; }
.col-count {
  font-size: 11px;
  font-weight: 700;
  background: var(--surface-2);
  color: var(--muted);
  border-radius: 999px;
  padding: 2px 8px;
}
.col-value { font-size: 10px; color: var(--muted); padding: 6px 14px 0; }

.col-body {
  padding: 10px;
  overflow-y: auto;
  flex: 1;
  min-height: 80px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.col.drag-over .col-body { background: rgba(59, 130, 246, .07); }

.card {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-left: 3px solid var(--primary);
  border-radius: 10px;
  padding: 11px 12px;
  cursor: grab;
  transition: border-color .15s, transform .1s;
}

.card:hover { border-color: #3d4864; transform: translateY(-1px); }
.card:active { cursor: grabbing; }
.card.dragging { opacity: .45; }

.card-name { font-size: 13px; font-weight: 700; margin-bottom: 2px; }
.card-emp { font-size: 11px; color: var(--muted); margin-bottom: 8px; }
.card-foot { display: flex; justify-content: space-between; align-items: center; }
.card-val { font-size: 12px; font-weight: 700; color: var(--success); }
.card-src {
  font-size: 9px;
  text-transform: uppercase;
  letter-spacing: .5px;
  color: var(--muted);
  background: var(--bg);
  padding: 2px 6px;
  border-radius: 4px;
}

.empty { text-align: center; color: var(--muted); font-size: 12px; padding: 24px 8px; }

.modal-overlay {
  display: none;
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, .6);
  backdrop-filter: blur(3px);
  place-items: center;
  z-index: 100;
  padding: 20px;
}
.modal-overlay.open { display: grid; }

.modal {
  width: 100%;
  max-width: 520px;
  max-height: 90vh;
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  box-shadow: var(--shadow);
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 22px;
  border-bottom: 1px solid var(--border);
}
.modal-head h2 { font-size: 16px; }

.icon-btn {
  background: none;
  border: none;
  color: var(--muted);
  font-size: 24px;
  cursor: pointer;
  line-height: 1;
  padding: 0 4px;
}
.icon-btn:hover { color: var(--text); }

.modal-body { padding: 20px 22px; }

.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }

.modal-foot { display: flex; gap: 10px; align-items: center; margin-top: 8px; }
.spacer { flex: 1; }

@media (max-width: 720px) {
  .board { height: auto; flex-direction: column; padding: 12px; }
  .col { flex: 1 0 auto; width: 100%; max-height: none; }
  .kpis { order: 3; width: 100%; }
  .grid-2 { grid-template-columns: 1fr; }
}
"""


APP_JS = """var ETAPAS = [
  { id: 'novo',        label: 'Novo Lead',   cor: '#94a3b8' },
  { id: 'contato',     label: 'Contato',     cor: '#38bdf8' },
  { id: 'qualificado', label: 'Qualificado', cor: '#818cf8' },
  { id: 'proposta',    label: 'Proposta',    cor: '#f59e0b' },
  { id: 'negociacao',  label: 'Negociacao',  cor: '#fb923c' },
  { id: 'ganho',       label: 'Ganho',       cor: '#10b981' },
  { id: 'perdido',     label: 'Perdido',     cor: '#ef4444' }
];

var leads = [];
var editando = null;
var $ = function (s) { return document.querySelector(s); };

function fmt(v) {
  return new Intl.NumberFormat('pt-BR', {
    style: 'currency', currency: 'BRL', maximumFractionDigits: 0
  }).format(v || 0);
}

async function api(url, opts) {
  opts = opts || {};
  var r = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    method: opts.method || 'GET',
    body: opts.body
  });
  if (r.status === 401) { location.href = '/login'; throw new Error('Sessao expirada'); }
  if (!r.ok) {
    var e = await r.json().catch(function () { return {}; });
    throw new Error(typeof e.detail === 'string' ? e.detail : 'Erro na operacao');
  }
  if (r.status === 204) return null;
  return r.json();
}

function esc(s) {
  var d = document.createElement('div');
  d.textContent = s === null || s === undefined ? '' : s;
  return d.innerHTML;
}

function renderBoard() {
  var board = $('#board');
  board.innerHTML = '';

  ETAPAS.forEach(function (etapa) {
    var itens = leads.filter(function (l) { return l.etapa === etapa.id; });
    var total = itens.reduce(function (s, l) { return s + (l.valor_estimado || 0); }, 0);

    var col = document.createElement('div');
    col.className = 'col';
    col.dataset.etapa = etapa.id;
    col.innerHTML = '<div class="col-head">'
      + '<span class="col-dot" style="background:' + etapa.cor + '"></span>'
      + '<span class="col-title">' + etapa.label + '</span>'
      + '<span class="col-count">' + itens.length + '</span>'
      + '</div>'
      + '<div class="col-value">' + fmt(total) + '</div>'
      + '<div class="col-body"></div>';

    var body = col.querySelector('.col-body');
    if (!itens.length) {
      body.innerHTML = '<div class="empty">Arraste um lead para ca</div>';
    } else {
      itens.forEach(function (lead) { body.appendChild(cardLead(lead, etapa.cor)); });
    }

    col.addEventListener('dragover', function (e) { e.preventDefault(); col.classList.add('drag-over'); });
    col.addEventListener('dragleave', function () { col.classList.remove('drag-over'); });
    col.addEventListener('drop', async function (e) {
      e.preventDefault();
      col.classList.remove('drag-over');
      var id = e.dataTransfer.getData('text/plain');
      var lead = leads.find(function (l) { return l.id === id; });
      if (!lead || lead.etapa === etapa.id) return;
      await moverLead(lead, etapa.id);
    });

    board.appendChild(col);
  });
}

function cardLead(lead, cor) {
  var el = document.createElement('div');
  el.className = 'card';
  el.draggable = true;
  el.style.borderLeftColor = cor;
  el.innerHTML = '<div class="card-name">' + esc(lead.nome) + '</div>'
    + (lead.empresa ? '<div class="card-emp">' + esc(lead.empresa) + '</div>' : '')
    + '<div class="card-foot">'
    + '<span class="card-val">' + fmt(lead.valor_estimado) + '</span>'
    + '<span class="card-src">' + esc(lead.origem) + '</span>'
    + '</div>';

  el.addEventListener('dragstart', function (e) {
    el.classList.add('dragging');
    e.dataTransfer.setData('text/plain', lead.id);
    e.dataTransfer.effectAllowed = 'move';
  });
  el.addEventListener('dragend', function () { el.classList.remove('dragging'); });
  el.addEventListener('click', function () { abrirModal(lead); });
  return el;
}

function renderKpis(d) {
  $('#kpis').innerHTML = '<div class="kpi"><span class="kpi-label">Leads</span>'
    + '<span class="kpi-value">' + d.total_leads + '</span></div>'
    + '<div class="kpi"><span class="kpi-label">Pipeline</span>'
    + '<span class="kpi-value">' + fmt(d.valor_total_pipeline) + '</span></div>'
    + '<div class="kpi"><span class="kpi-label">Ganho</span>'
    + '<span class="kpi-value">' + fmt(d.valor_ganho) + '</span></div>'
    + '<div class="kpi"><span class="kpi-label">Conversao</span>'
    + '<span class="kpi-value">' + d.taxa_conversao + '%</span></div>';
}

async function carregar() {
  var resultados = await Promise.all([api('/api/leads'), api('/api/dashboard')]);
  leads = resultados[0];
  renderKpis(resultados[1]);
  renderBoard();
}

async function moverLead(lead, etapa) {
  var anterior = lead.etapa;
  lead.etapa = etapa;
  renderBoard();
  try {
    await api('/api/leads/' + lead.id, {
      method: 'PATCH',
      body: JSON.stringify({ etapa: etapa })
    });
    renderKpis(await api('/api/dashboard'));
  } catch (e) {
    lead.etapa = anterior;
    renderBoard();
    alert(e.message);
  }
}

function abrirModal(lead) {
  editando = lead || null;
  $('#modal-title').textContent = lead ? 'Editar Lead' : 'Novo Lead';
  $('#lead-id').value = lead ? lead.id : '';
  $('#f-nome').value = lead ? lead.nome : '';
  $('#f-empresa').value = lead && lead.empresa ? lead.empresa : '';
  $('#f-email').value = lead && lead.email ? lead.email : '';
  $('#f-telefone').value = lead && lead.telefone ? lead.telefone : '';
  $('#f-valor').value = lead ? lead.valor_estimado : 0;
  $('#f-obs').value = lead && lead.observacoes ? lead.observacoes : '';
  $('#f-etapa').innerHTML = ETAPAS.map(function (e) {
    return '<option value="' + e.id + '">' + e.label + '</option>';
  }).join('');
  $('#f-etapa').value = lead ? lead.etapa : 'novo';
  $('#btn-excluir').style.display = lead ? 'inline-flex' : 'none';
  $('#modal').classList.add('open');
  $('#f-nome').focus();
}

function fecharModal() {
  $('#modal').classList.remove('open');
  editando = null;
}

function init() {
  $('#btn-novo').addEventListener('click', function () { abrirModal(null); });
  $('#modal-close').addEventListener('click', fecharModal);
  $('#btn-cancelar').addEventListener('click', fecharModal);
  $('#modal').addEventListener('click', function (e) {
    if (e.target.id === 'modal') fecharModal();
  });

  $('#form-lead').addEventListener('submit', async function (e) {
    e.preventDefault();
    var payload = {
      nome: $('#f-nome').value.trim(),
      empresa: $('#f-empresa').value.trim() || null,
      email: $('#f-email').value.trim() || null,
      telefone: $('#f-telefone').value.trim() || null,
      valor_estimado: Number($('#f-valor').value || 0),
      etapa: $('#f-etapa').value,
      observacoes: $('#f-obs').value.trim() || null
    };

    try {
      if (editando) {
        await api('/api/leads/' + editando.id, {
          method: 'PATCH',
          body: JSON.stringify(payload)
        });
      } else {
        payload.origem = 'manual';
        await api('/api/leads', {
          method: 'POST',
          body: JSON.stringify(payload)
        });
      }
      fecharModal();
      await carregar();
    } catch (err) {
      alert(err.message);
    }
  });

  $('#btn-excluir').addEventListener('click', async function () {
    if (!editando || !confirm('Excluir o lead "' + editando.nome + '"?')) return;
    try {
      await api('/api/leads/' + editando.id, { method: 'DELETE' });
      fecharModal();
      await carregar();
    } catch (err) {
      alert(err.message);
    }
  });

  carregar().catch(function (e) { alert(e.message); });
}

document.addEventListener('DOMContentLoaded', init);
"""


ARQUIVOS = {
    "app/static/login.html": LOGIN_HTML,
    "app/static/captura.html": CAPTURA_HTML,
    "app/static/index.html": INDEX_HTML,
    "app/static/style.css": STYLE_CSS,
    "app/static/app.js": APP_JS,
}


def main():
    raiz = Path.cwd()
    criados = []
    sobrescritos = []

    for relativo, conteudo in ARQUIVOS.items():
        destino = raiz / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            sobrescritos.append(relativo)
        destino.write_text(conteudo, encoding="utf-8")
        criados.append(relativo)

    print(str(len(criados)) + " arquivos escritos.")
    if sobrescritos:
        print(str(len(sobrescritos)) + " ja existiam e foram sobrescritos:")
        for p in sobrescritos:
            print("  - " + p)
    print("")
    print("Proximo passo:")
    print("  python -m venv .venv")
    print("  .venv\\Scripts\\Activate.ps1")
    print("  pip install -r requirements.txt")
    print("  copy .env.example .env")
    print("  uvicorn app.main:app --reload")


if __name__ == "__main__":
    main()