#!/usr/bin/env python3
import os
import json
import urllib.request

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

MBOT_BRIDGE_URL = os.getenv("MBOT_BRIDGE_URL", "http://127.0.0.1:8095").rstrip("/")

INTENT_MAP = {
    "move_forward": "F",
    "forward": "F",
    "move_backward": "B",
    "backward": "B",
    "turn_left": "L",
    "left": "L",
    "turn_right": "R",
    "right": "R",
    "stop": "S",
    "scan_area": "D",
    "dist": "D",
    "distance": "D",
    "patrol_room": "F",
    "introduce": "I",
}


class BoleNode(Node):
    def __init__(self):
        super().__init__("bole_node")
        self.status_pub = self.create_publisher(String, "/robot/status", 10)
        self.create_subscription(String, "/mila/command", self.on_command, 10)
        self.create_subscription(String, "/bole/command", self.on_command, 10)
        self.get_logger().info(f"Bole ROS 2 Node spreman (/bole/command i /mila/command -> {MBOT_BRIDGE_URL})")

    def _publish_status(self, payload: dict):
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self.status_pub.publish(msg)

    def _post_mbot(self, path: str, payload: dict) -> dict:
        url = f"{MBOT_BRIDGE_URL}{path}"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def on_command(self, msg: String):
        try:
            data = json.loads(msg.data)
        except Exception as e:
            self.get_logger().error(f"Neispravan JSON na topicu: {e}")
            return

        intent = str(data.get("intent", "")).strip().lower()
        duration = float(data.get("duration", 0.6))
        say_text = data.get("say") or data.get("text")

        if intent == "say" or (say_text and intent not in INTENT_MAP):
            payload = {"c": "S", "t": 0.0, "say": str(say_text or ""), "source": "mila_ros2"}
        else:
            cmd = INTENT_MAP.get(intent)
            if not cmd:
                self.get_logger().warning(f"Nepoznat intent: {intent}")
                return
            payload = {"c": cmd, "t": duration, "source": "mila_ros2"}
            if say_text:
                payload["say"] = str(say_text)

        try:
            res = self._post_mbot("/cmd", payload)
            self.get_logger().info(f"Bole izvrsio ({payload.get('c')}, {duration}s): {res}")
            self._publish_status({"ok": True, "intent": intent, "bridge_response": res})
        except Exception as e:
            self.get_logger().error(f"Greska pri slanju ka mBot mostu: {e}")
            self._publish_status({"ok": False, "intent": intent, "error": str(e)})


def main(args=None):
    rclpy.init(args=args)
    node = BoleNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
