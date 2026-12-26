#!/usr/bin/env python3
import os
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

HTTP_PORT = int(os.getenv("ROS_BRIDGE_PORT", "8090"))


class MilaBridgeNode(Node):
    def __init__(self):
        super().__init__("mila_bridge_node")
        self.pub = self.create_publisher(String, "/mila/command", 10)
        self.get_logger().info(f"mila_bridge_node spreman (HTTP :{HTTP_PORT} -> /mila/command)")

    def publish_command(self, payload: dict):
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self.pub.publish(msg)
        self.get_logger().info(f"Objavljeno na /mila/command: {msg.data}")


def make_handler(ros_node: MilaBridgeNode):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, data: dict):
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/status":
                self._send_json(200, {"ok": True, "node": "mila_bridge_node", "topic": "/mila/command"})
            else:
                self._send_json(404, {"ok": False, "error": "Nepoznata GET putanja"})

        def do_POST(self):
            if self.path != "/command":
                self._send_json(404, {"ok": False, "error": "Koristi POST /command"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception as e:
                self._send_json(400, {"ok": False, "error": f"Neispravan JSON: {e}"})
                return

            if not isinstance(data, dict) or not data.get("intent"):
                self._send_json(400, {"ok": False, "error": "Nedostaje obavezno polje 'intent'"})
                return

            ros_node.publish_command(data)
            self._send_json(200, {"ok": True, "status": "IDLE_TO_EXEC", "forwarded": data})

        def log_message(self, format, *args):
            pass

    return Handler


def main(args=None):
    rclpy.init(args=args)
    node = MilaBridgeNode()
    server = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), make_handler(node))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
