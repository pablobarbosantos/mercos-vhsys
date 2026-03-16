"""
Entry point do serviço de integração Mercos ↔ vhsys.

Uso:
  python main.py              → inicia o scheduler (roda para sempre)
  python main.py --agora      → executa um ciclo imediato e sai (útil p/ testes)
  python main.py --setup-mapa → popula mapa de clientes e produtos do vhsys
"""

import os
import sys
import time
import logging
import schedule
from dotenv import load_dotenv

# ── Carrega variáveis de ambiente ─────────────────────────────
load_dotenv()

# ── Logging ──────────────────────────────────────────────────
LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, "sync.log"), encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)

logger = logging.getLogger(__name__)


def main():
    from src.sync_service import SyncService

    service = SyncService()
    service.setup()

    args = sys.argv[1:]

    # ── Executar UM ciclo (modo teste rápido) ─────────────────
    if "--agora" in args:
        logger.info("=== Modo manual: executando um ciclo agora ===")
        service.sincronizar_pedidos()
        logger.info("=== Ciclo concluído. Encerrando. ===")
        return

    # ── Popular mapa de clientes/produtos ────────────────────
    if "--setup-mapa" in args:
        _popular_mapa(service)
        return

    # ── Scheduler contínuo ───────────────────────────────────
    intervalo = int(os.getenv("POLL_INTERVAL_MINUTES", 5))

    logger.info(
        f"=== Serviço iniciado. Sincronizando pedidos a cada {intervalo} minuto(s). ==="
    )

    # roda na largada
    service.sincronizar_pedidos()

    schedule.every(intervalo).minutes.do(service.sincronizar_pedidos)

    while True:
        schedule.run_pending()
        time.sleep(5)


def _popular_mapa(service):
    """
    Popula o banco local com o mapa cnpj → vhsys_id e codigo → vhsys_id.
    Rodar uma vez antes de iniciar a integração de pedidos.
    """
    from src import database as db

    logger.info("=== Populando mapa de clientes e produtos do vhsys ===")

    # ── Clientes ─────────────────────────────────────────────
    try:
        clientes = service.vhsys.listar_clientes()

        for c in clientes:
            doc = (
                c.get("cnpj_cpf")
                or c.get("cpf_cnpj")
                or c.get("cnpj")
                or c.get("cpf")
                or ""
            )

            vhsys_id = c.get("id") or c.get("codigo")

            if doc and vhsys_id:
                db.salvar_cliente(doc, vhsys_id)

        logger.info(f"✓ {len(clientes)} clientes mapeados.")

    except Exception as e:
        logger.error(f"Erro ao mapear clientes: {e}")

    # ── Produtos ─────────────────────────────────────────────
    try:
        produtos = service.vhsys.listar_produtos()

        for p in produtos:
            codigo = str(
                p.get("codigo")
                or p.get("referencia")
                or p.get("id")
                or ""
            )

            vhsys_id = p.get("id") or p.get("codigo")

            if codigo and vhsys_id:
                db.salvar_produto(codigo, vhsys_id)

        logger.info(f"✓ {len(produtos)} produtos mapeados.")

    except Exception as e:
        logger.error(f"Erro ao mapear produtos: {e}")

    logger.info("=== Mapa populado. Agora execute: python main.py ===")


if __name__ == "__main__":
    main()