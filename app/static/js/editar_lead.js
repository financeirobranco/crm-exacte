/* Edicao de lead — componente unico para pre-validacao e Kanban.

   Instalacao: <script src="/static/js/editar_lead.js"></script>

   Nao depende de nenhuma funcao da aplicacao (api, esc, toast, brl).
   Expoe window.EditarLead.abrir(id).

   Gatilhos:
     1. qualquer elemento com onclick chamando EditarLead.abrir('id')
     2. elementos com [data-editar-lead="id"]
     3. duplo clique em card com [data-id] ou [data-lead-id],
        apenas quando o card NAO tem onclick proprio

   Para atualizar a tela depois de salvar, defina window.aoAtualizarLead.
   Sem isso, a pagina recarrega.
*/
(function () {
  'use strict';

  var UFS = ['AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG',
             'PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO'];

  var GRUPOS = [
    { titulo: 'Identificacao', campos: [
      { nome: 'nome', rotulo: 'Nome do contato', obrig: true },
      { nome: 'empresa', rotulo: 'Empresa' },
      { nome: 'documento', rotulo: 'CNPJ / CPF' },
      { nome: 'razao_social', rotulo: 'Razao social' },
      { nome: 'nome_fantasia', rotulo: 'Nome fantasia' },
      { nome: 'situacao_cadastral', rotulo: 'Situacao cadastral' }
    ]},
    { titulo: 'Contato', campos: [
      { nome: 'email', rotulo: 'E-mail', tipo: 'email' },
      { nome: 'telefone', rotulo: 'Telefone', tipo: 'tel' }
    ]},
    { titulo: 'Endereco', campos: [
      { nome: 'cep', rotulo: 'CEP' },
      { nome: 'endereco', rotulo: 'Endereco', largo: true },
      { nome: 'municipio', rotulo: 'Municipio' },
      { nome: 'uf', rotulo: 'UF', tipo: 'uf' }
    ]},
    { titulo: 'Dados fiscais', campos: [
      { nome: 'cnae_principal', rotulo: 'CNAE principal' },
      { nome: 'cnae_descricao', rotulo: 'Descricao do CNAE', largo: true },
      { nome: 'capital_social', rotulo: 'Capital social', tipo: 'numero' },
      { nome: 'data_abertura', rotulo: 'Data de abertura' }
    ]},
    { titulo: 'Comercial', campos: [
      { nome: 'valor_estimado', rotulo: 'Valor estimado', tipo: 'numero' },
      { nome: 'observacoes', rotulo: 'Observacoes', tipo: 'textarea', largo: true }
    ]}
  ];

  var MODAL_ID = 'modal-editar-lead';
  var atual = null;
  var original = {};
  var salvando = false;

  // -------------------------------------------------------------- util

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function requisitar(url, metodo, corpo) {
    var opcoes = { method: metodo, credentials: 'same-origin', headers: {} };
    if (corpo !== undefined) {
      opcoes.headers['Content-Type'] = 'application/json';
      opcoes.body = JSON.stringify(corpo);
    }
    return fetch(url, opcoes).then(function (resposta) {
      return resposta.text().then(function (texto) {
        var dados = null;
        try { dados = texto ? JSON.parse(texto) : null; } catch (e) { dados = null; }
        if (!resposta.ok) {
          var msg = (dados && (dados.detail || dados.message)) ||
                    ('Erro ' + resposta.status);
          if (typeof msg !== 'string') msg = 'Erro ' + resposta.status;
          throw new Error(msg);
        }
        return dados;
      });
    });
  }

  function avisar(msg, tipo) {
    if (typeof window.toast === 'function') {
      window.toast(msg, tipo || 'ok');
    } else if (window.console) {
      console.log('[editar_lead] ' + msg);
    }
  }

  // ------------------------------------------------------------- modal

  function montarModal() {
    if (document.getElementById(MODAL_ID)) return;

    var corpo = '';

    GRUPOS.forEach(function (grupo) {
      corpo += '<div class="ed-grupo">' +
        '<span class="ed-grupo-titulo">' + esc(grupo.titulo) + '</span>' +
        '<div class="ed-grade">';

      grupo.campos.forEach(function (campo) {
        var id = 'ed-' + campo.nome;
        var entrada;

        if (campo.tipo === 'textarea') {
          entrada = '<textarea id="' + id + '" rows="3"></textarea>';
        } else if (campo.tipo === 'uf') {
          entrada = '<select id="' + id + '"><option value="">--</option>' +
            UFS.map(function (u) { return '<option>' + u + '</option>'; }).join('') +
            '</select>';
        } else {
          var tipo = campo.tipo === 'numero' ? 'number'
                   : campo.tipo === 'email' ? 'email'
                   : campo.tipo === 'tel' ? 'tel' : 'text';
          var extra = campo.tipo === 'numero' ? ' step="0.01" min="0"' : '';
          entrada = '<input id="' + id + '" type="' + tipo + '"' + extra +
                    ' autocomplete="off">';
        }

        corpo += '<label class="ed-campo' +
          (campo.largo || campo.tipo === 'textarea' ? ' ed-largo' : '') + '">' +
          '<span>' + esc(campo.rotulo) +
          (campo.obrig ? ' <b class="ed-obrig">*</b>' : '') + '</span>' +
          entrada + '</label>';
      });

      corpo += '</div></div>';
    });

    var wrap = document.createElement('div');
    wrap.className = 'modal-fundo oculto';
    wrap.id = MODAL_ID;
    wrap.setAttribute('role', 'dialog');
    wrap.setAttribute('aria-modal', 'true');
    wrap.innerHTML =
      '<div class="modal modal-largo">' +
        '<header class="modal-topo">' +
          '<div class="ed-cabecalho">' +
            '<h2 id="ed-titulo">Editar lead</h2>' +
            '<p class="pequeno" id="ed-subtitulo"></p>' +
          '</div>' +
          '<button type="button" class="btn-icone" data-fechar-edicao ' +
            'aria-label="Fechar">&times;</button>' +
        '</header>' +
        '<form id="ed-form" novalidate>' +
          '<div class="ed-corpo">' + corpo + '</div>' +
          '<p class="erro" id="ed-erro"></p>' +
          '<footer class="modal-rodape">' +
            '<div class="linha-botoes">' +
              '<button type="button" class="btn btn-fantasma" ' +
                'data-fechar-edicao>Cancelar</button>' +
              '<button type="submit" class="btn btn-primario" id="ed-salvar">' +
                'Salvar alteracoes</button>' +
            '</div>' +
          '</footer>' +
        '</form>' +
      '</div>';

    document.body.appendChild(wrap);

    wrap.querySelectorAll('[data-fechar-edicao]').forEach(function (b) {
      b.addEventListener('click', fechar);
    });

    wrap.addEventListener('mousedown', function (e) {
      if (e.target === wrap) fechar();
    });

    document.getElementById('ed-form').addEventListener('submit', salvar);

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !wrap.classList.contains('oculto')) fechar();
    });
  }

  // ------------------------------------------------------------- dados

  function preencher(lead) {
    GRUPOS.forEach(function (grupo) {
      grupo.campos.forEach(function (campo) {
        var el = document.getElementById('ed-' + campo.nome);
        if (!el) return;
        var v = lead[campo.nome];
        el.value = (v === null || v === undefined) ? '' : v;
      });
    });
  }

  function coletarDelta() {
    var delta = {};

    GRUPOS.forEach(function (grupo) {
      grupo.campos.forEach(function (campo) {
        var el = document.getElementById('ed-' + campo.nome);
        if (!el) return;

        var bruto = el.value.trim();
        var novo;

        if (campo.tipo === 'numero') {
          novo = bruto === '' ? 0 : Number(bruto);
        } else {
          novo = bruto === '' ? null : bruto;
        }

        var antigo = original[campo.nome];

        if (campo.tipo === 'numero') {
          if (Math.abs(Number(antigo || 0) - Number(novo || 0)) > 0.004) {
            delta[campo.nome] = novo;
          }
        } else {
          var a = (antigo === null || antigo === undefined) ? '' : String(antigo);
          var n = (novo === null) ? '' : String(novo);
          if (a !== n) delta[campo.nome] = novo;
        }
      });
    });

    return delta;
  }

  // ------------------------------------------------------------- acoes

  function abrir(leadId) {
    if (!leadId) return;
    montarModal();

    var modal = document.getElementById(MODAL_ID);
    var erro = document.getElementById('ed-erro');
    var botao = document.getElementById('ed-salvar');

    erro.textContent = '';
    botao.disabled = true;
    document.getElementById('ed-titulo').textContent = 'Carregando...';
    document.getElementById('ed-subtitulo').textContent = '';
    modal.classList.remove('oculto');

    requisitar('/api/leads/' + encodeURIComponent(leadId), 'GET')
      .then(function (lead) {
        atual = lead;
        original = {};
        Object.keys(lead).forEach(function (k) { original[k] = lead[k]; });

        preencher(lead);

        document.getElementById('ed-titulo').textContent =
          lead.razao_social || lead.empresa || lead.nome || 'Editar lead';

        var partes = [];
        if (lead.cnpj_formatado || lead.documento) {
          partes.push(lead.cnpj_formatado || lead.documento);
        }
        if (lead.municipio) {
          partes.push(lead.municipio + '/' + (lead.uf || ''));
        }
        if (lead.etapa) partes.push('Funil: ' + lead.etapa);
        if (lead.pre_etapa) partes.push('Triagem: ' + lead.pre_etapa);
        document.getElementById('ed-subtitulo').textContent = partes.join('  |  ');
      })
      .catch(function (e) {
        erro.textContent = e.message;
      })
      .then(function () {
        botao.disabled = false;
      });
  }

  function salvar(evento) {
    evento.preventDefault();
    if (!atual || salvando) return;

    var erro = document.getElementById('ed-erro');
    var botao = document.getElementById('ed-salvar');

    var delta = coletarDelta();

    if (!Object.keys(delta).length) {
      fechar();
      avisar('Nenhuma alteracao para salvar', 'aviso');
      return;
    }

    salvando = true;
    erro.textContent = '';
    botao.disabled = true;
    botao.textContent = 'Salvando...';

    requisitar('/api/leads/' + encodeURIComponent(atual.id), 'PATCH', delta)
      .then(function (r) {
        var lead = (r && r.lead) ? r.lead : atual;
        atual = lead;

        fechar();
        aplicarNaTela(lead);

        avisar(
          'Lead atualizado: ' + ((r && r.campos) || []).join(', '),
          'ok'
        );
      })
      .catch(function (e) {
        erro.textContent = e.message;
      })
      .then(function () {
        salvando = false;
        botao.disabled = false;
        botao.textContent = 'Salvar alteracoes';
      });
  }

  function fechar() {
    var modal = document.getElementById(MODAL_ID);
    if (modal) modal.classList.add('oculto');
    atual = null;
    original = {};
  }

  // ---------------------------------------------------- atualizar tela

  function aplicarNaTela(lead) {
    if (typeof window.aoAtualizarLead === 'function') {
      window.aoAtualizarLead(lead);
      return;
    }

    var alvo = document.querySelector('[data-lead-id="' + lead.id + '"]') ||
               document.querySelector('[data-id="' + lead.id + '"]');

    if (!alvo) {
      window.location.reload();
      return;
    }

    var mudou = false;

    alvo.querySelectorAll('[data-campo]').forEach(function (el) {
      var campo = el.getAttribute('data-campo');
      if (lead[campo] === undefined) return;
      var v = lead[campo];
      el.textContent = (v === null || v === '') ? '--' : v;
      mudou = true;
    });

    if (!mudou) window.location.reload();
  }

  // ------------------------------------------------------- instalacao

  function containerDoLead(el) {
    var no = el;
    while (no && no !== document.body) {
      if (no.tagName === 'TR') return no;
      if (no.classList && (
            no.classList.contains('card-lead') ||
            no.classList.contains('card') ||
            no.classList.contains('kanban-card')
          )) return no;
      no = no.parentElement;
    }
    return el;
  }

  function idDoElemento(el) {
    if (!el || !el.getAttribute) return null;
    return el.getAttribute('data-editar-lead') ||
           el.getAttribute('data-lead-id') ||
           el.getAttribute('data-id') ||
           null;
  }

  document.addEventListener('click', function (e) {
    var botao = e.target.closest('[data-editar-lead]');
    if (!botao) return;
    e.preventDefault();
    abrir(botao.getAttribute('data-editar-lead'));
  });

  document.addEventListener('dblclick', function (e) {
    if (e.target.closest('#' + MODAL_ID)) return;
    if (e.target.closest('a, button, input, select, textarea')) return;

    var container = containerDoLead(e.target);

    // card com onclick proprio (pre-validacao) nao abre edicao no duplo clique
    if (container && container.onclick) return;
    if (e.target.onclick) return;

    var id = idDoElemento(container) || idDoElemento(e.target);
    if (!id) return;

    e.preventDefault();
    abrir(id);
  });

  window.EditarLead = {
    abrir: abrir,
    fechar: fechar,
    montar: montarModal
  };
})();