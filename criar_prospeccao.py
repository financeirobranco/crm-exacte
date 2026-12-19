"""Adiciona a tela de prospeccao ao CRM: backend + frontend."""

from pathlib import Path


BACKEND_PATCH = r'''

# ==================== PROSPECCAO ====================

import httpx
import threading
import uuid as _uuid

_PROSPECCOES = {}
_BRASILAPI_URL = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"


def _limpar_cnpj(valor: str) -> str:
    return "".join(c for c in valor if c.isdigit())


def _consultar_cnpj(cnpj: str) -> dict:
    with httpx.Client(timeout=20.0) as client:
        r = client.get(_BRASILAPI_URL.format(cnpj=cnpj))
        if r.status_code == 404:
            return {"erro": "CNPJ nao encontrado"}
        if r.status_code != 200:
            return {"erro": "HTTP " + str(r.status_code)}
        return r.json()


def _processar_prospeccao(job_id: str, cnpjs: list, filtros: dict, db_factory):
    job = _PROSPECCOES[job_id]
    job["total"] = len(cnpjs)

    for cnpj in cnpjs:
        job["processados"] += 1
        dados = _consultar_cnpj(cnpj)

        if "erro" in dados:
            job["erros"].append({"cnpj": cnpj, "motivo": dados["erro"]})
            continue

        if filtros.get("uf") and dados.get("uf", "").upper() != filtros["uf"].upper():
            job["pulados"] += 1
            continue

        if filtros.get("cidade"):
            mun = (dados.get("municipio") or "").upper()
            if filtros["cidade"].upper() not in mun:
                job["pulados"] += 1
                continue

        if filtros.get("cnae"):
            cnae = str(dados.get("cnae_fiscal") or "")
            if not cnae.startswith(filtros["cnae"]):
                job["pulados"] += 1
                continue

        db = db_factory()
        try:
            existe = db.query(Lead).filter(Lead.documento == cnpj).first()
            if existe:
                job["pulados"] += 1
                continue

            email = dados.get("email") or None
            tel = dados.get("ddd_telefone_1") or None
            lead = Lead(
                nome=dados.get("razao_social") or dados.get("nome_fantasia") or "Empresa " + cnpj,
                empresa=dados.get("nome_fantasia") or dados.get("razao_social"),
                documento=cnpj,
                email=email,
                telefone=tel,
                etapa="novo",
                origem="prospeccao",
                valor_estimado=0,
                observacoes="CNAE: " + str(dados.get("cnae_fiscal_descricao") or "-")
                            + " | Situacao: " + str(dados.get("descricao_situacao_cadastral") or "-")
                            + " | " + str(dados.get("municipio") or "") + "/" + str(dados.get("uf") or ""),
            )
            db.add(lead)
            db.commit()
            job["criados"] += 1
        except Exception as exc:
            db.rollback()
            job["erros"].append({"cnpj": cnpj, "motivo": str(exc)})
        finally:
            db.close()

        time.sleep(1.1)

    job["status"] = "concluido"


@app.post("/api/prospeccao")
def iniciar_prospeccao(payload: dict, db: Session = Depends(get_db)):
    brutos = payload.get("cnpjs") or []
    filtros = {
        "uf": (payload.get("uf") or "").strip().upper() or None,
        "cidade": (payload.get("cidade") or "").strip() or None,
        "cnae": (payload.get("cnae") or "").strip() or None,
    }

    cnpjs = []
    vistos = set()
    invalidos = []
    for b in brutos:
        c = _limpar_cnpj(str(b))
        if len(c) != 14:
            invalidos.append(str(b))
            continue
        if c in vistos:
            continue
        vistos.add(c)
        cnpjs.append(c)

    if not cnpjs:
        raise HTTPException(400, "Nenhum CNPJ valido informado")

    job_id = str(_uuid.uuid4())
    _PROSPECCOES[job_id] = {
        "status": "processando",
        "total": len(cnpjs),
        "processados": 0,
        "criados": 0,
        "pulados": 0,
        "erros": [],
        "invalidos": invalidos,
    }

    from app.database import SessionLocal
    t = threading.Thread(
        target=_processar_prospeccao,
        args=(job_id, cnpjs, filtros, SessionLocal),
        daemon=True,
    )
    t.start()

    return {"job_id": job_id, "total": len(cnpjs), "invalidos": invalidos}


@app.get("/api/prospeccao/{job_id}")
def status_prospeccao(job_id: str):
    job = _PROSPECCOES.get(job_id)
    if not job:
        raise HTTPException(404, "Job nao encontrado")
    return job


@app.get("/prospeccao", response_class=HTMLResponse)
def pagina_prospeccao():
    caminho = Path(__file__).parent / "static" / "prospeccao.html"
    return caminho.read_text(encoding="utf-8")

# ==================== FIM PROSPECCAO ====================
'''


PROSPECCAO_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Prospeccao - CRM</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="topbar">
    <div class="brand">CRM<span>Prospeccao</span></div>
    <div class="topbar-actions">
      <a class="btn btn-ghost" href="/">Voltar ao Kanban</a>
    </div>
  </header>

  <main style="max-width:880px;margin:0 auto;padding:24px">
    <form id="form-prosp" class="auth-card" style="max-width:100%">
      <h1 style="font-size:18px;margin-bottom:6px">Buscar leads por CNPJ</h1>
      <p class="auth-sub">Cole os CNPJs (um por linha). O sistema consulta a base publica,
        cria os leads e ignora os que ja existem.</p>

      <label>CNPJs
        <textarea id="f-cnpjs" rows="8" placeholder="12345678000190
98765432000110"></textarea>
      </label>

      <div class="grid-2">
        <label>UF (filtro opcional)<input id="f-uf" maxlength="2" placeholder="PR"></label>
        <label>Cidade (filtro opcional)<input id="f-cidade" placeholder="Curitiba"></label>
      </div>
      <label>CNAE (filtro opcional)<input id="f-cnae" placeholder="4930202"></label>

      <button type="submit" class="btn btn-primary" id="btn-go">Iniciar prospeccao</button>
    </form>

    <div id="painel" style="display:none;margin-top:20px" class="auth-card">
      <h2 style="font-size:15px;margin-bottom:12px">Progresso</h2>
      <div style="background:#0f1420;border-radius:8px;height:10px;overflow:hidden">
        <div id="barra" style="height:100%;width:0;background:#3b82f6;transition:width .3s"></div>
      </div>
      <p id="resumo" style="font-size:13px;color:#8b95ab;margin-top:12px"></p>
      <div id="detalhes" style="font-size:12px;color:#8b95ab;margin-top:8px"></div>
    </div>
  </main>

  <script>
    var form = document.getElementById('form-prosp');

    function parseCnpjs(txt) {
      return txt.split(/[\\s,;]+/).map(function (s) { return s.trim(); }).filter(Boolean);
    }

    form.addEventListener('submit', async function (e) {
      e.preventDefault();
      var cnpjs = parseCnpjs(document.getElementById('f-cnpjs').value);
      if (!cnpjs.length) { alert('Cole ao menos um CNPJ.'); return; }

      var btn = document.getElementById('btn-go');
      btn.disabled = true; btn.textContent = 'Iniciando...';

      try {
        var r = await fetch('/api/prospeccao', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            cnpjs: cnpjs,
            uf: document.getElementById('f-uf').value,
            cidade: document.getElementById('f-cidade').value,
            cnae: document.getElementById('f-cnae').value
          })
        });
        if (!r.ok) throw new Error((await r.json()).detail || 'Erro');
        var job = await r.json();
        document.getElementById('painel').style.display = 'block';
        acompanhar(job.job_id);
      } catch (err) {
        alert(err.message);
        btn.disabled = false; btn.textContent = 'Iniciar prospeccao';
      }
    });

    async function acompanhar(id) {
      var r = await fetch('/api/prospeccao/' + id);
      var s = await r.json();
      var pct = s.total ? Math.round(s.processados / s.total * 100) : 0;
      document.getElementById('barra').style.width = pct + '%';
      document.getElementById('resumo').textContent =
        s.processados + ' de ' + s.total + ' consultados | '
        + s.criados + ' criados | ' + s.pulados + ' pulados | '
        + s.erros.length + ' erros';

      var d = '';
      if (s.invalidos && s.invalidos.length) {
        d += 'CNPJs invalidos: ' + s.invalidos.length + '<br>';
      }
      if (s.erros.length) {
        d += 'Ultimos erros:<br>';
        s.erros.slice(-5).forEach(function (e) {
          d += '  ' + e.cnpj + ': ' + e.motivo + '<br>';
        });
      }
      document.getElementById('detalhes').innerHTML = d;

      if (s.status === 'concluido') {
        var btn = document.getElementById('btn-go');
        btn.disabled = false; btn.textContent = 'Iniciar prospeccao';
      } else {
        setTimeout(function () { acompanhar(id); }, 2000);
      }
    }
  </script>
</body>
</html>
"""


def main():
    raiz = Path.cwd()
    main_py = raiz / "app" / "main.py"

    if not main_py.exists():
        print("ERRO: app/main.py nao encontrado. Rode na raiz do projeto.")
        return

    texto = main_py.read_text(encoding="utf-8")

    if "FIM PROSPECCAO" in texto:
        print("Prospeccao ja instalada em app/main.py. Nada a fazer no backend.")
    else:
        main_py.write_text(texto + BACKEND_PATCH, encoding="utf-8")
        print("Backend: bloco de prospeccao adicionado em app/main.py")

    destino = raiz / "app" / "static" / "prospeccao.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(PROSPECCAO_HTML, encoding="utf-8")
    print("Frontend: app/static/prospeccao.html criado")

    print("")
    print("IMPORTANTE: adicione httpx ao requirements.txt")
    print("  httpx")
    print("")
    print("Depois: pip install httpx && uvicorn app.main:app --reload")


if __name__ == "__main__":
    main()