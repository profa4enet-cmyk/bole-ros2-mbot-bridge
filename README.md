# bole-ros2-mbot-bridge

Lagan Python HTTP/TCP bridge koji povezuje Mila-AI (OpenWebUI / LLM), ROS 2 Jazzy čvor, Android/Termux telefon i fizičkog Makeblock mBot v1.1 robota (Bole).

## Arhitektura

Mila-AI (LLM / OpenWebUI) -> ROS 2 Jazzy (mila-ros-bridge -> /mila/command -> bole-ros-node) -> Termux (mbot_bridge.py :8095) -> TCP :8888 -> Makeblock mBot v1.1 (Arduino mCore skeč)

## FAST_PATH vs SLOW_PATH

- FAST_PATH: Direktne komande kretanja sa Web džojstika (/), hitni STOP (S), merenje udaljenosti (D) i brze direktne komande bez LLM poziva.
- SLOW_PATH: Glasovni unos sa telefona (/face -> STT -> Mila-AI LLM) i komande koje nose generisani tekst (say) ili dolaze iz LLM sloja.

## Pokretanje

1. Kopiraj .env.example u .env i popuni vrednosti: cp .env.example .env
2. Pokreni bridge: python3 mbot_bridge.py
3. Interfejsi:
   - Web džojstik: http://<IP>:8095/
   - Animirano lice i glasovni unos: http://<IP>:8095/face
   - Stanje i poslednja putanja: http://<IP>:8095/state

## Dalji rad: URML

Planirana je standardizacija poruka i komandi kroz URML (Unified Robot Markup Language) sloj.
