/* Utilitários globais do Exacte CRM */

function esc(valor) {
  return String(valor == null ? '' : valor).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  });
}

function brl(valor) {
  return 'R$ ' + Number(valor || 0).toLocaleString('pt-BR', {
    minimumFractionDigits: 2, maximumFractionDigits: 2
  });
}

function dataBR(iso) {
  if (!iso) return '—';
  var d = new Date(iso);
  return d.toLocaleDateString('pt-BR');
}

function formatarCnpj(cnpj) {
  var c = String(cnpj || '').replace(/\D/g, '');
  if (c.length !== 14) return c;
  return c.slice(0, 2) + '.' + c.slice(2, 5) + '.' + c.slice(5, 8) +
    '/' + c.slice(8, 12) + '-' + c.slice(12);
}

async function api(url, metodo, corpo) {
  var opcoes = { method: metodo || 'GET', headers: {} };

  if (corpo !== undefined) {
    opcoes.headers['Content-Type'] = 'application/json';
    opcoes.body = JSON.stringify(corpo);
  }

  var resposta = await fetch(url, opcoes);

  if (resposta.status === 401 && url.indexOf('/auth/') === -1) {
    window.location.href = '/entrar';
    return null;
  }

  var texto = await resposta.text();
  var dados = {};

  if (texto) {
    try { dados = JSON.parse(texto); } catch (e) { dados = {}; }
  }

  if (!resposta.ok) {
    throw new Error(dados.detail || ('Erro ' + resposta.status));
  }
  return dados;
}

function toast(mensagem, tipo) {
  var caixa = document.getElementById('toasts');
  if (!caixa) return;

  var el = document.createElement('div');
  el.className = 'toast ' + (tipo || '');
  el.textContent = mensagem;
  caixa.appendChild(el);

  setTimeout(function () { el.remove(); }, 3200);
}

function aplicarTema(tema) {
  document.documentElement.dataset.theme = tema;
}

function alternarTema() {
  var atual = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
  aplicarTema(atual);
  localStorage.setItem('exacte.tema', atual);
}

function definirTema(tema) {
  if (tema === 'sistema') {
    var prefere = window.matchMedia('(prefers-color-scheme: light)').matches
      ? 'light' : 'dark';
    aplicarTema(prefere);
    localStorage.removeItem('exacte.tema');
  } else {
    aplicarTema(tema);
    localStorage.setItem('exacte.tema', tema);
  }

  document.querySelectorAll('[data-tema]').forEach(function (b) {
    b.classList.toggle('ativo', b.dataset.tema === tema);
  });
}

function alternarSidebar() {
  var barra = document.getElementById('sidebar');
  if (barra) barra.classList.toggle('aberta');
}

async function sair() {
  try {
    await fetch('/api/auth/sair', { method: 'POST' });
  } catch (e) { /* ignora */ }
  window.location.href = '/entrar';
}

(function () {
  if (!localStorage.getItem('exacte.tema')) {
    var prefere = window.matchMedia('(prefers-color-scheme: light)').matches
      ? 'light' : 'dark';
    document.documentElement.dataset.theme = prefere;
  }
})();