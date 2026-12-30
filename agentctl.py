"""CLI local para observar trabajos UMA y aprobar pasos como operador humano."""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def request(url, agent_token, path, data=None, approval_token=None):
    headers = {"Authorization": "Bearer " + agent_token}
    raw = None
    if data is not None:
        raw = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if approval_token:
        headers["X-UMA-Approval"] = approval_token
    req = urllib.request.Request(url.rstrip("/") + path, data=raw, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read())
        except ValueError:
            detail = {"error": str(exc)}
        raise RuntimeError("HTTP %s: %s" % (exc.code, detail.get("error", detail))) from None
    except OSError as exc:
        raise RuntimeError("No se pudo conectar con UMA: " + str(exc)) from None


def main():
    parser = argparse.ArgumentParser(description="UMA Agent CLI: ver trabajos y aprobar operaciones")
    parser.add_argument("--url", default="http://127.0.0.1:8766")
    parser.add_argument("--state", default=str(Path.home() / ".uma"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="listar trabajos recientes")
    sub.add_parser("queue", help="ver ocupación y límites de la cola")
    sub.add_parser("audit", help="verificar integridad de la auditoría local")
    cancel = sub.add_parser("cancel", help="cancelar un trabajo")
    cancel.add_argument("job_id")
    resume = sub.add_parser("resume", help="reanudar un trabajo fallido/cancelado; exige confirmación humana")
    resume.add_argument("job_id")
    show = sub.add_parser("show", help="ver un trabajo")
    show.add_argument("job_id")
    events = sub.add_parser("events", help="ver eventos")
    events.add_argument("--after", type=int, default=0)
    approve = sub.add_parser("approve", help="aprobar un paso pendiente como operador humano")
    approve.add_argument("job_id")
    safety = sub.add_parser("safety", help="consultar o controlar el kill switch local")
    safety.add_argument("action", choices=("status", "stop", "start"))
    schedule = sub.add_parser("schedule", help="administrar automatizaciones locales")
    schedule_sub = schedule.add_subparsers(dest="schedule_action", required=True)
    schedule_sub.add_parser("list", help="listar automatizaciones")
    schedule_add = schedule_sub.add_parser("add", help="crear desde un archivo JSON; inicia desactivada")
    schedule_add.add_argument("spec_file")
    for action in ("enable", "disable", "remove"):
        item = schedule_sub.add_parser(action)
        item.add_argument("schedule_id")
    args = parser.parse_args()

    state = Path(args.state).expanduser()
    try:
        agent_token = (state / "agent.token").read_text(encoding="utf-8").strip()
        if args.command == "list":
            result = request(args.url, agent_token, "/v1/jobs")
        elif args.command == "queue":
            result = request(args.url, agent_token, "/v1/queue")
        elif args.command == "audit":
            result = request(args.url, agent_token, "/v1/audit/verify")
        elif args.command == "cancel":
            answer = input("¿Cancelar el trabajo " + args.job_id + "? Escribe CANCELAR: ").strip()
            if answer != "CANCELAR":
                print("No se canceló.")
                return 0
            result = request(args.url, agent_token, "/v1/jobs/" + args.job_id + "/cancel", {})
        elif args.command == "resume":
            answer = input("Reanudar puede repetir el paso pendiente. ¿Continuar? Escribe REANUDAR: ").strip()
            if answer != "REANUDAR":
                print("No se reanudó.")
                return 0
            human_token = (state / "agent-approval.token").read_text(encoding="utf-8").strip()
            result = request(args.url, agent_token, "/v1/jobs/" + args.job_id + "/resume", {}, approval_token=human_token)
        elif args.command == "show":
            result = request(args.url, agent_token, "/v1/jobs/" + args.job_id)
        elif args.command == "events":
            result = request(args.url, agent_token, "/v1/events?after=" + str(max(0, args.after)))
        elif args.command == "safety":
            if args.action == "status":
                result = request(args.url, agent_token, "/v1/safety")
            else:
                word = "DETENER" if args.action == "stop" else "REANUDAR"
                answer = input("Acción de seguridad " + args.action + ". Escribe " + word + ": ").strip()
                if answer != word:
                    print("Sin cambios.")
                    return 0
                human_token = (state / "agent-approval.token").read_text(encoding="utf-8").strip()
                endpoint = "/v1/safety/kill" if args.action == "stop" else "/v1/safety/release"
                result = request(args.url, agent_token, endpoint, {}, approval_token=human_token)
        elif args.command == "schedule":
            if args.schedule_action == "list":
                result = request(args.url, agent_token, "/v1/schedules")
            else:
                human_token = (state / "agent-approval.token").read_text(encoding="utf-8").strip()
                if args.schedule_action == "add":
                    spec = json.loads(Path(args.spec_file).expanduser().read_text(encoding="utf-8"))
                    print("AUTOMATIZACIÓN PROPUESTA:")
                    print(json.dumps(spec, ensure_ascii=False, indent=2))
                    answer = input("Se creará DESACTIVADA. Escribe PROGRAMAR: ").strip()
                    if answer != "PROGRAMAR":
                        print("No se creó.")
                        return 0
                    result = request(args.url, agent_token, "/v1/schedules", spec, approval_token=human_token)
                else:
                    answer = input("¿Confirmas " + args.schedule_action + " de " + args.schedule_id + "? Escribe CONFIRMAR: ").strip()
                    if answer != "CONFIRMAR":
                        print("Sin cambios.")
                        return 0
                    result = request(args.url, agent_token, "/v1/schedules/" + args.schedule_id + "/" + args.schedule_action, {}, approval_token=human_token)
        else:
            result = request(args.url, agent_token, "/v1/jobs/" + args.job_id)
            pending = result.get("pending_approval")
            if not pending:
                print("Este trabajo no tiene una aprobación pendiente.")
                print(json.dumps(result.get("job", {}), ensure_ascii=False, indent=2))
                return 1
            print("TRABAJO:")
            print(json.dumps(result["job"], ensure_ascii=False, indent=2))
            print("\nOPERACIÓN QUE SE VA A APROBAR:")
            print(json.dumps(pending["step"], ensure_ascii=False, indent=2))
            answer = input("¿Apruebas exactamente esta operación? Escribe SI: ").strip()
            if answer != "SI":
                print("No se aprobó.")
                return 0
            human_token = (state / "agent-approval.token").read_text(encoding="utf-8").strip()
            result = request(args.url, agent_token, "/v1/jobs/" + args.job_id + "/approve",
                             {"step_index": pending["index"], "fingerprint": pending["fingerprint"]},
                             approval_token=human_token)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print("ERROR:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
