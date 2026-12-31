"""Read-only protocol checks against the two running loopback services."""

import httpx
import websocket
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg

UI = "http://127.0.0.1:8501"
API = "http://127.0.0.1:8000"
NAV = {"Dashboard", "Documents", "AI Chat", "Summaries", "Compare", "Research", "Evaluation"}


def check(scheme, counts):
    ws = websocket.create_connection(
        "ws://127.0.0.1:8501/_stcore/stream",
        origin=UI,
        subprotocols=["streamlit"],
        timeout=30,
        http_no_proxy=["127.0.0.1"],
    )
    try:
        request = BackMsg()
        request.rerun_script.context_info.color_scheme = scheme
        request.rerun_script.context_info.url = UI
        ws.send_binary(request.SerializeToString())
        html = []
        buttons = set()
        configured = False
        for _ in range(160):
            msg = ForwardMsg.FromString(ws.recv())
            kind = msg.WhichOneof("type")
            if kind == "new_session":
                session = msg.new_session
                assert session.custom_theme.light.primary_color.lower() == "#5849d8"
                assert session.custom_theme.dark.primary_color.lower() == "#9584ff"
                assert session.config.toolbar_mode == 2 and not session.config.gather_usage_stats
                configured = True
            elif kind == "delta":
                el = msg.delta.new_element
                assert not el.HasField("exception"), "Streamlit emitted an exception"
                if el.HasField("heading"):
                    html.append(el.heading.body)
                if el.HasField("html"):
                    html.append(el.html.body)
                if el.HasField("button"):
                    buttons.add(el.button.label)
            elif kind == "script_finished":
                assert msg.script_finished == 0
                break
        else:
            raise RuntimeError("Dashboard did not finish")
        assert configured and NAV <= buttons
        page = "".join(html)
        for marker in (
            "System status",
            "Recent activity",
            "@media(max-width:640px)",
            "--art:",
            "overflow-wrap:anywhere",
        ):
            assert marker in page, marker
        for label, key in [
            ("Documents", "documents"),
            ("Processed", "processed"),
            ("Indexed chunks", "chunks"),
            ("Questions asked", "questions"),
        ]:
            assert f"{label}</div><strong>{counts[key]:,}</strong>" in page, label
        print(f"{scheme} session passed. Seven navigation items and four live counters verified.")
    finally:
        ws.close()


def main():
    with httpx.Client(trust_env=False, timeout=20) as client:
        client.get(UI).raise_for_status()
        client.get(UI + "/_stcore/health").raise_for_status()
        assert client.get(API + "/health").raise_for_status().json()["status"] == "ok"
        counts = client.get(API + "/api/v1/workspace/overview").raise_for_status().json()["counts"]
        schema = client.get(API + "/openapi.json").raise_for_status().json()["paths"]
        print(
            sum(len(methods) for methods in schema.values()),
            "operations across",
            len(schema),
            "paths",
        )
    for scheme in ("light", "dark"):
        check(scheme, counts)


if __name__ == "__main__":
    main()
