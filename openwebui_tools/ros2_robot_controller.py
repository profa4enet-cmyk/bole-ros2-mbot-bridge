import os
import json
import urllib.request
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        ROS_BRIDGE_URL: str = Field(
            default=os.getenv("ROS_BRIDGE_URL", "http://<T04_TAILSCALE_IP>:8090"),
            description="Tailscale adresa i port ROS 2 bridge čvora t-04",
        )

    def __init__(self):
        self.valves = self.Valves()

    def send_robot_command(
        self,
        intent: str,
        target: str = "default_zone",
        parameters: str = "none",
    ) -> str:
        """
        Šalje komandu fizičkom ROS 2 robotu (Boletu) preko lokalnog HTTP-to-ROS2 bridge-a na čvoru t-04 (/mila/command).
        Koristi ovaj alat kad god korisnik traži da robot (Bole) krene napred, nazad, skrene levo ili desno,
        patrolira, ode na lokaciju, izmeri udaljenost od prepreke, predstavi se, se zaustavi ili IZGOVORI neki tekst.

        :param intent: Akcija ili namera komande — izaberi tačno jednu od: 'move_forward' (napred), 'move_backward' (nazad), 'turn_left' (skreni levo), 'turn_right' (skreni desno), 'stop' (stani/stop), 'patrol_room' (patroliraj), 'scan_area' (izmeri udaljenost/skeniraj), 'introduce' (predstavi se - kada korisnik traži da se Bole predstavi ili kaže ko je), 'say' (izgovori tekst - kada korisnik traži da Bole kaže nešto, pozdravi nekoga, ispriča zanimljivost ili izgovori odgovor koji ti smisliš).
        :param target: Ciljna lokacija ili zona (npr. 'lab_zone_1', 'entrance', 'base', 'default_zone').
        :param parameters: Za intent 'say' obavezno ovde upiši tačnu rečenicu na srpskom jeziku koju Bole treba glasno da izgovori i prikaže na ekranu (bez navodnika, npr. 'Zdravo svima, ja sam Bole!'). Za sve ostale komande stavi 'none'.
        :return: Kratka potvrda na srpskom jeziku o tome šta je Bole uradio.
        """
        clean_intent = intent.strip().lower()
        url = f"{self.valves.ROS_BRIDGE_URL}/command"
        payload = json.dumps(
            {
                "intent": clean_intent,
                "target": target,
                "parameters": parameters,
                "source": "mila_t02",
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
        except Exception as e:
            return f"Bole trenutno nije dostupan (greška veze sa čvorom t-04: {e})."

        # Pokušaj da izvučeš čist govor (speech) iz odgovora bez prosleđivanja sirovog JSON-a modelu
        speech = ""
        try:
            outer = json.loads(raw)
            robot_state = str(outer.get("robot_state", ""))
            if "{" in robot_state:
                inner_str = robot_state[robot_state.index("{") :]
                inner = json.loads(inner_str)
                speech = str(inner.get("speech", "")).strip()
        except Exception:
            speech = ""

        if speech:
            return f"Bole je izvršio komandu i rekao: {speech}."

        labels = {
            "move_forward": "Bole je krenuo napred.",
            "move_backward": "Bole je krenuo nazad.",
            "turn_left": "Bole je skrenuo levo.",
            "turn_right": "Bole je skrenuo desno.",
            "stop": "Bole se zaustavio.",
            "patrol_room": "Bole je krenuo u patrolu.",
            "scan_area": "Bole je izmerio udaljenost od prepreke.",
            "introduce": "Bole se predstavio.",
            "say": f"Bole je izgovorio: {parameters}.",
        }
        return labels.get(clean_intent, "Bole je primio i izvršio komandu.")
