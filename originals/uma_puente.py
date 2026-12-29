"""Puente UMA <-> ChatGPT (servidor MCP).
pip install "mcp>=1.12,<2"
python uma_puente.py
ChatGPT solo PROPONE comandos; tú los apruebas en UMA."""
import itertools, json, os, secrets
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

KEY = os.environ.get("UMA_KEY") or secrets.token_urlsafe(24)
PORT = int(os.environ.get("PORT", 8000))
jobs, ids = {}, itertools.count(1)
mcp = FastMCP("UMA", stateless_http=True, streamable_http_path=f"/{KEY}/mcp",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

@mcp.tool()
def proponer_comando(comando: str) -> str:
    """Envía un comando a la terminal UMA. El usuario debe aprobarlo allí.
    Comandos: ls cd mkdir touch cat echo cp mv rm grep tree python pip train predict.
    Usa > para escribir archivos. Devuelve el id para consultar el resultado."""
    if len(jobs) >= 200: jobs.pop(next(iter(jobs)))
    i = next(ids)
    jobs[i] = {"id": i, "cmd": comando[:20000], "result": None}
    return f"Comando {i} enviado. Pide al usuario que lo apruebe en UMA."

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def ver_resultado(id: int) -> str:
    """Muestra el resultado de un comando enviado a UMA."""
    j = jobs.get(id)
    if not j: return "No existe ese id."
    return j["result"] if j["result"] is not None else "Pendiente de aprobación."

@mcp.custom_route(f"/{KEY}/cola", methods=["GET"])
async def cola(req):
    return JSONResponse([j for j in jobs.values() if j["result"] is None])

@mcp.custom_route(f"/{KEY}/res", methods=["POST"])
async def res(req):
    d = json.loads(await req.body())
    if d["id"] in jobs: jobs[d["id"]]["result"] = str(d["result"])[:20000]
    return JSONResponse({"ok": True})

app = mcp.streamable_http_app()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])
print(f"\nClave secreta. Añade tu dirección https delante:\n  UMA:     /{KEY}\n  ChatGPT: /{KEY}/mcp\n")
uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False)
