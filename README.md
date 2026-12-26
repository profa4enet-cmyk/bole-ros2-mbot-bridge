# bole-ros2-mbot-bridge

100% lokalni, privacy-first most koji povezuje lokalni LLM (Mila-AI na OpenWebUI), ROS 2 Jazzy i fizičkog robota Bole (Motorola E40 + Termux + Makeblock mBot v1.1) preko privatne Tailscale mreže — bez cloud API-ja i otvorenih portova ka internetu.

## Arhitektura

- OpenWebUI / Mila-AI (t-02): openwebui_tools/ros2_robot_controller.py -> HTTP POST /command (:8090)
- ROS 2 Jazzy (t-04): ros2_nodes/mila_bridge_node.py (/mila/command) i ros2_nodes/bole_node.py (/robot/status) -> HTTP POST /cmd (:8095)
- Motorola E40 / Termux: mbot_bridge.py (FAST_PATH / SLOW_PATH, Web Džojstik /, Lice & TTS /face) -> TCP 127.0.0.1:8888
- Makeblock mBot v1.1 (mCore): mbot_firmware.ino (F/B/L/R/S/D, 500ms watchdog, Ultrasonic Port 3 / pin A3)

## Struktura repozitorijuma

- mbot_bridge.py — HTTP/TCP most za Termux (port 8095 -> 127.0.0.1:8888)
- mbot_firmware.ino — Arduino C++ firmver za mCore ploču (500ms watchdog, Port 3 / pin A3)
- ros2_nodes/mila_bridge_node.py — HTTP POST /command (:8090) -> /mila/command
- ros2_nodes/bole_node.py — ROS 2 pretplatnik -> mbot_bridge.py (:8095) i /robot/status
- openwebui_tools/ros2_robot_controller.py — OpenWebUI alat za Mila-AI
- .env.example — Primer promenljivih okruženja (bez privatnih IP adresa)

## Pokretanje

1. mBot v1.1: učitati mbot_firmware.ino u Arduino IDE (ploča Arduino Uno), ultrazvuk na Port 3 (A3).
2. Motorola E40: pokrenuti BT/TCP Bridge (port 8888), zatim python3 mbot_bridge.py (port 8095).
3. ROS 2 (t-04): pokrenuti mila_bridge_node.py i bole_node.py sa podešenim ROS_BRIDGE_PORT i MBOT_BRIDGE_URL.
4. OpenWebUI (t-02): dodati openwebui_tools/ros2_robot_controller.py i podesiti ROS_BRIDGE_URL u Valves.
