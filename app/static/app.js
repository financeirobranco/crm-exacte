var ETAPAS = [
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
