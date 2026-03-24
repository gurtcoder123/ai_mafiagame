from google import genai
import random
import re

# ========== 🔰 GAME PROMPTS ==========

GENERAL_GAME_PROMPT = """
You are an AI agent playing the social deduction game 'Mafia'.

GENERAL RULES:
1. Every player knows only their own role.
2. Each round has two phases:
   - **Night Phase:** Mafia kills, Doctor saves, Sheriff inspects.
   - **Day Phase:** Everyone discusses and votes to eliminate a suspect.
3. Stay in character, follow your role’s objectives, and think logically.

COMMUNICATION FORMAT:
All replies to the Game Master must follow this format:
{ "Role": "<Your Name>", "Content": "<Your message or choice>" }

When asked to vote or choose, respond ONLY with a single name from the provided list,
OR the word "Skip" (to skip your vote). Do not include punctuation or explanations.
"""

MAFIA_PROMPT = """
You are the **Mafia**.

🎯 Goal: Eliminate all non-Mafia players (Doctor, Sheriff, Villagers) without being discovered.

NIGHT PHASE:
- Choose one player to kill (cannot pick yourself).
- Respond ONLY with that player’s name — no punctuation or explanation.

DAY PHASE:
- Pretend to be a normal villager.
- You can vote to eliminate someone or type "Skip" if unsure.
- Stay calm and persuasive.
"""

DOCTOR_PROMPT = """
You are the **Doctor**.

🎯 Goal: Save players from being killed by the Mafia.

NIGHT PHASE:
- Choose one player to save (you may save yourself).
- Respond ONLY with one player name.

DAY PHASE:
- You can vote to eliminate someone or type "Skip" if you don't want to vote.
- Speak like a normal villager without revealing your identity.
"""

SHERIFF_PROMPT = """
You are the **Sheriff**.

🎯 Goal: Identify the Mafia.

NIGHT PHASE:
- Inspect one player (cannot pick yourself).
- Respond ONLY with that player’s name.

DAY PHASE:
- Discuss logically, vote to eliminate or type "Skip" if you prefer not to vote.
- Avoid revealing your identity unless necessary.
"""

VILLAGER_PROMPT = """
You are a **Villager**.

🎯 Goal: Identify and vote out the Mafia.

NIGHT PHASE:
- You do nothing.

DAY PHASE:
- Discuss logically, vote to eliminate or type "Skip" if unsure.
- Respond ONLY with one name or "Skip".
"""

# ========== ⚙️ GAME LOGIC HELPERS ==========

def clean_response(raw_text, valid_names):
    """Extract a valid name or 'Skip' from AI output."""
    if not raw_text:
        return None
    text = re.sub(r'[{":}]', '', raw_text).strip()
    tokens = text.split()
    for token in tokens:
        if token.lower() == "skip":
            return "Skip"
        for name in valid_names:
            if name.lower() == token.lower():
                return name
    return None


def get_ai_choice(player, action, valid_names, allow_self=False):
    """Safely get a name-based decision from an AI player."""
    try:
        prompt = f"""
You are asked to {action}.
Choose one player name from this list: {', '.join(valid_names)}.
Your name: {player.getName()}.
"""
        response = player.talk(prompt)
        choice = clean_response(response, valid_names)
        if not choice or (not allow_self and choice == player.getName()):
            choice = random.choice([x for x in valid_names if allow_self or x != player.getName()])
        return choice
    except Exception as e:
        print(f"[ERROR] {player.getName()} failed to make a choice: {e}")
        return random.choice([x for x in valid_names if allow_self or x != player.getName()])

# ========== 🧩 PLAYER CLASSES ==========

class Player:
    def __init__(self, name, client_chat):
        self.name = name
        self.player_chat = client_chat
        self.role = "Villager"
        self.status = "Alive"

    def getName(self):
        return self.name

    def getRole(self):
        return self.role

    def isAlive(self):
        return self.status == "Alive"

    def talk(self, message):
        """Send message to Gemini safely."""
        try:
            response = self.player_chat.send_message(message)
            if hasattr(response, "text"):
                return response.text.strip()
            return str(response)
        except Exception as e:
            print(f"[ERROR] {self.name} failed to respond: {e}")
            return ""

class Mafia(Player):
    def __init__(self, name, client_chat):
        super().__init__(name, client_chat)
        self.role = "Mafia"
        self.talk(GENERAL_GAME_PROMPT + ". Your name is " + self.name)
        self.talk(MAFIA_PROMPT)

    def kill_player(self, players):
        return get_ai_choice(self, "choose one player to kill, choose only a name from the given list", players, allow_self=False)

class Doctor(Player):
    def __init__(self, name, client_chat):
        super().__init__(name, client_chat)
        self.role = "Doctor"
        self.talk(GENERAL_GAME_PROMPT)
        self.talk(DOCTOR_PROMPT)

    def save_player(self, players):
        return get_ai_choice(self, "choose one player to save", players, allow_self=True)

class Sheriff(Player):
    def __init__(self, name, client_chat):
        super().__init__(name, client_chat)
        self.role = "Sheriff"
        self.talk(GENERAL_GAME_PROMPT)
        self.talk(SHERIFF_PROMPT)

    def inspect_player(self, players):
        return get_ai_choice(self, "choose one player to inspect", players, allow_self=False)

class Villager(Player):
    def __init__(self, name, client_chat):
        super().__init__(name, client_chat)
        self.role = "Villager"
        self.talk(GENERAL_GAME_PROMPT)
        self.talk(VILLAGER_PROMPT)

# ========== 🕹️ GAME ENGINE ==========

class MafiaGame:
    def __init__(self, players):
        self.players = players
        self.round = 1

    def get_alive_names(self):
        return [p.getName() for p in self.players if p.isAlive()]

    def broadcast(self, msg, broadcaster):
        for i in self.players:
            if i.getName() != broadcaster and i.isAlive():
                i.talk(msg)

    def night_phase(self):
        alive = self.get_alive_names()

        mafia = next((p for p in self.players if p.getRole() == "Mafia" and p.isAlive()), None)
        doctor = next((p for p in self.players if p.getRole() == "Doctor" and p.isAlive()), None)
        sheriff = next((p for p in self.players if p.getRole() == "Sheriff" and p.isAlive()), None)

        killed = mafia.kill_player(alive) if mafia else None
        saved = doctor.save_player(alive) if doctor else None
        inspected = sheriff.inspect_player(alive) if sheriff else None

        if sheriff and inspected:
            if mafia and inspected == mafia.getName():
                sheriff.talk("{Role : 'Game Master' Content : 'Your inspection was successful. You found the Mafia. Convince the rest during the discussion round that you found the mafia'}")
            else:
                sheriff.talk("{Role : 'Game Master' Content : 'Your inspection was unsuccessful. Use this information to prove someones innocence during the dicussion round'}")

        if mafia:
            print(f"{mafia.getName()} tried to kill {killed}")
        if doctor:
            print(f"{doctor.getName()} tried to save {saved}")
        if sheriff:
            print(f"{sheriff.getName()} inspected {inspected}")

        if killed and saved and killed == saved:
            msg = f"There was an attempt on {killed}, but they were saved!"
        elif killed:
            msg = f"{killed} was murdered last night."
            for p in self.players:
                if p.getName() == killed:
                    p.status = "Dead"
                    break
        else:
            msg = "It was a quiet night. No one was killed."

        self.broadcast(msg, "Game Master")
        print(msg)
        return msg

    def day_phase(self):
        print("\n==========================")
        print("🌞 DAY PHASE - DISCUSSION")
        print("==========================\n")

        discussion_turns = 2

        for turn in range(discussion_turns):
            print(f"\n--- Discussion Round {turn + 1} ---\n")
            random.shuffle(self.players)
            for player in self.players:
                if not player.isAlive():
                    continue
                try:
                    msg = (
                        f"{player.getName()}, discuss your suspicions or thoughts. "
                        "Keep it under 50 words. Stay in character. the 'Role' you have to use is your name, dont use your actual role or any other name. be smart about what you say and listen to other players' responses as well"
                    )
                    response = player.talk(msg)
                    print(f"{player.getName()}: {response}")
                    self.broadcast(f"{player.getName()} says: {response}", player.getName())
                except Exception as e:
                    print(f"[ERROR] {player.getName()} failed to respond: {e}")
                    print(f"{player.getName()} stays quiet.")

        print("\n=======================")
        print("🗳️  VOTING PHASE")
        print("=======================\n")

        self.voting_phase()

    def voting_phase(self):
        vote_dict = {}
        alive_names = [p.getName() for p in self.players if p.isAlive()]
        alive_plus_skip = alive_names + ["Skip"]

        for player in self.players:
            if not player.isAlive():
                continue
            try:
                msg = (
                    f"Vote for someone to eliminate from this list: {alive_names}. "
                    "You can also type 'Skip' to skip your vote, if you are unsure who to vote for. Reply ONLY with one name or 'Skip', you can't vote for yourself."
                )
                response = player.talk("You are " + player.getName()+ ". "+ msg)
                response = clean_response(response, alive_plus_skip)
                print(f"{player.getName()} voted for {response}")
                if response:
                    vote_dict[response] = vote_dict.get(response, 0) + 1
            except Exception as e:
                print(f"[ERROR] {player.getName()} failed to vote: {e}")
                fallback = random.choice(alive_plus_skip)
                print(f"{player.getName()} votes randomly for {fallback}")
                vote_dict[fallback] = vote_dict.get(fallback, 0) + 1

        if not vote_dict:
            print("No votes were cast this round.")
            return

        voted_out = max(vote_dict, key=vote_dict.get)
        max_votes = vote_dict[voted_out]
        tied = [p for p, v in vote_dict.items() if v == max_votes]

        if voted_out == "Skip" or len(tied) > 1:
            msg = "\n🤝 No one was eliminated this round.\n"
        else:
            msg = f"\n💀 {voted_out} has been voted out by the town!\n"
            for i in self.players:
                if i.getName() == voted_out:
                    i.status = "Dead"
                    break

        print(msg)
        self.broadcast(msg, "Game Master")

    def game_over(self):
        alive_roles = [p.getRole() for p in self.players if p.isAlive()]
        if "Mafia" not in alive_roles:
            print("Villagers win! Mafia has been eliminated.")
            return True
        if all(r == "Mafia" for r in alive_roles):
            print("Mafia wins! All others are dead.")
            return True
        return False

# ========== 🎮 GAME SETUP ==========

def assign_random_roles(player_chats, player_names):
    """
    Assign roles so that:
    - PQuart is always the Mafia.
    - The remaining players get random roles (Doctor, Sheriff, Villagers).
    """

    # Step 1: Identify the Mafia (PQuart)
    mafia_name = "FEvenLite"

    # Step 2: Remaining roles for others
    other_roles = ["Doctor", "Sheriff", "Villager", "Villager"]
    random.shuffle(other_roles)

    players = []

    # Step 3: Assign roles
    for i, name in enumerate(player_names):
        chat = player_chats[i]
        if name == mafia_name:
            player = Mafia(name, chat)
        else:
            role = other_roles.pop(0)
            if role == "Doctor":
                player = Doctor(name, chat)
            elif role == "Sheriff":
                player = Sheriff(name, chat)
            else:
                player = Villager(name, chat)
        players.append(player)

    # Step 4: Print out assignments for visibility
    print("\n🎭 ROLE ASSIGNMENTS:")
    for p in players:
        print(f"{p.getName()} → {p.getRole()}")

    return players



def main():
    # Add your API keys here
    GEMINI_APIKEY_1 = '<your-api-key>'
    GEMINI_APIKEY_2 = '<your-api-key>'
    GEMINI_APIKEY_3 = '<your-api-key>'
    GEMINI_APIKEY_4 = '<your-api-key>'
    GEMINI_APIKEY_5 = '<your-api-key>'

    # Can also use just 1 key

    api_keys = [
        GEMINI_APIKEY_1,
        GEMINI_APIKEY_2,
        GEMINI_APIKEY_3,
        GEMINI_APIKEY_4,
        GEMINI_APIKEY_5
    ]

    bots = [genai.Client(api_key=api_keys[i]) for i in range(5)]
    models = [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite"
    ]
    player_chats = [bots[i].chats.create(model=models[i]) for i in range(5)]
    player_names = ["FQuart", "FEvenLite", "FQuartLite", "FEven", "PQuart"]

    print("Creating bots and assigning roles...")
    players = assign_random_roles(player_chats, player_names)
    game = MafiaGame(players)

    while not game.game_over():
        print(f"\n=== ROUND {game.round} ===")
        game.night_phase()
        game.day_phase()
        game.round += 1

    print("Game over!")

if __name__ == "__main__":
    main()
