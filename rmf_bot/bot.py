import discord
from discord.ui import Button, View
from discord.ext import tasks
import os
from dotenv import load_dotenv
import json
from datetime import datetime, time, timezone, timedelta

load_dotenv()

# --- Konfiguracja ---
DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
CHANNEL_ID = int(os.getenv('CHANNEL_ID'))
INVITE_URL = 'https://discord.gg/3FzKk9NqXX'

# --- Zmienne globalne ---
# Uprawnienia bota (intents)
# Pamiętaj, aby włączyć uprawnienia "Server Members Intent" i "Voice State Intent" w Discord Developer Portal!
intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
intents.members = True
bot = discord.Client(intents=intents)

# --- Przechowywanie danych ---
LEADERBOARD_FILE = 'leaderboard.json'
LEADERBOARD_CHANNEL_ID = 1446533102108147814
leaderboard_data = {}
leaderboard_message_id = None
voice_start_times = {}

# --- Dane do ankiety Roleplay ---
ROLEPLAY_POLL_CHANNEL_ID = 1437132763827540029
roleplay_poll_data = {}
roleplay_poll_message_id = None


def load_data():
    global leaderboard_data, leaderboard_message_id
    if os.path.exists(LEADERBOARD_FILE):
        with open(LEADERBOARD_FILE, 'r') as f:
            try:
                data = json.load(f)
                if isinstance(data, dict) and "users" in data:
                    leaderboard_data = data.get("users", {})
                    leaderboard_message_id = data.get("leaderboard_message_id")
                else: # Kompatybilność wsteczna
                    leaderboard_data = data
                    leaderboard_message_id = None
            except json.JSONDecodeError:
                leaderboard_data = {}
                leaderboard_message_id = None
    else:
        leaderboard_data = {}
        leaderboard_message_id = None

def save_data():
    data_to_save = {
        "leaderboard_message_id": leaderboard_message_id,
        "users": leaderboard_data
    }
    with open(LEADERBOARD_FILE, 'w') as f:
        json.dump(data_to_save, f, indent=4)

# --- Widok ankiety Roleplay ---
class RoleplayPollView(View):
    def __init__(self):
        super().__init__(timeout=None) # Widok nie wygasa

    async def handle_vote(self, interaction: discord.Interaction, option: str):
        user_id = str(interaction.user.id)

        # Sprawdź, czy użytkownik już głosował
        for opt, users in roleplay_poll_data.items():
            if user_id in users:
                await interaction.response.send_message("Już zagłosowałeś w tej ankiecie!", ephemeral=True)
                return

        # Dodaj głos
        if option not in roleplay_poll_data:
            roleplay_poll_data[option] = []
        roleplay_poll_data[option].append(user_id)
        await interaction.response.send_message(f"Zagłosowałeś na: **{option}**", ephemeral=True)
        
    @discord.ui.button(label="14:00", style=discord.ButtonStyle.primary, custom_id="rp_poll_1400")
    async def time_14(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "14:00")

    @discord.ui.button(label="15:00", style=discord.ButtonStyle.primary, custom_id="rp_poll_1500")
    async def time_15(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "15:00")

    @discord.ui.button(label="16:00", style=discord.ButtonStyle.primary, custom_id="rp_poll_1600")
    async def time_16(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "16:00")

    @discord.ui.button(label="17:00", style=discord.ButtonStyle.primary, custom_id="rp_poll_1700")
    async def time_17(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "17:00")

# --- Zadania cykliczne (Tasks) ---
# Ustawienie strefy czasowej na Polskę (UTC+2)
tz_poland = timezone(timedelta(hours=2))

# Czas wysłania ankiety: 22:00
time_send = time(22, 0, tzinfo=tz_poland)

# Czas ogłoszenia wyników: 13:00
time_announce = time(13, 0, tzinfo=tz_poland)


async def generate_leaderboard_embeds():
    # Sortowanie po czasie na VC
    sorted_voice_time = sorted(leaderboard_data.items(), key=lambda item: item[1].get('voice_time', 0), reverse=True)
    
    # Sortowanie po liczbie wiadomości
    sorted_message_count = sorted(leaderboard_data.items(), key=lambda item: item[1].get('message_count', 0), reverse=True)

    # Tworzenie embeda dla czasu na VC
    embed_voice = discord.Embed(title="🏆 Topka Serwera - Czas na VC 🏆", description="Ranking użytkowników pod względem czasu spędzonego na kanałach głosowych.", color=discord.Color.blue())
    embed_voice.set_footer(text=f"Aktualizacja: {datetime.now(tz_poland).strftime('%Y-%m-%d %H:%M:%S')}")
    if not sorted_voice_time:
        embed_voice.add_field(name="Brak danych", value="Nikt jeszcze nie rozmawiał na kanałach głosowych.", inline=False)
    else:
        for i, (user_id, data) in enumerate(sorted_voice_time[:10], 1):
            user_name = data.get('name', f'Użytkownik {user_id}')
            total_seconds = data.get('voice_time', 0)
            hours = int(total_seconds // 3600)
            minutes = int((total_seconds % 3600) // 60)
            embed_voice.add_field(name=f"{i}. {user_name}", value=f"{hours}h {minutes}m", inline=False)

    # Tworzenie embeda dla liczby wiadomości
    embed_messages = discord.Embed(title="📝 Topka Serwera - Wiadomości 📝", description="Ranking użytkowników pod względem liczby wysłanych wiadomości.", color=discord.Color.green())
    if not sorted_message_count:
        embed_messages.add_field(name="Brak danych", value="Nikt jeszcze nie napisał żadnej wiadomości.", inline=False)
    else:
        for i, (user_id, data) in enumerate(sorted_message_count[:10], 1):
            user_name = data.get('name', f'Użytkownik {user_id}')
            message_count = data.get('message_count', 0)
            embed_messages.add_field(name=f"{i}. {user_name}", value=f"{message_count} wiadomości", inline=False)

    return [embed_voice, embed_messages]

@tasks.loop(minutes=15)
async def update_leaderboard():
    global leaderboard_message_id
    channel = bot.get_channel(LEADERBOARD_CHANNEL_ID)
    if not channel:
        print(f"BŁĄD: Nie można znaleźć kanału topki o ID {LEADERBOARD_CHANNEL_ID}")
        return
    
    embeds = await generate_leaderboard_embeds()

    message_to_edit = None
    if leaderboard_message_id:
        try:
            message_to_edit = await channel.fetch_message(leaderboard_message_id)
        except discord.NotFound:
            print("Nie znaleziono wiadomości topki, tworzę nową.")
            leaderboard_message_id = None

    if message_to_edit:
        try:
            await message_to_edit.edit(embeds=embeds)
            print("Zaktualizowano topkę.")
        except Exception as e:
            print(f"Nie udało się edytować wiadomości topki: {e}")
            # Jeśli edycja się nie powiedzie, spróbuj wysłać nową wiadomość
            leaderboard_message_id = None
    
    if not leaderboard_message_id:
        try:
            new_message = await channel.send(embeds=embeds)
            leaderboard_message_id = new_message.id
            save_data()
            print("Utworzono nową wiadomość z topką.")
        except Exception as e:
            print(f"Nie udało się wysłać nowej wiadomości z topką: {e}")

@update_leaderboard.before_loop
async def before_update_leaderboard():
    await bot.wait_until_ready()
    print("Rozpoczynam pętlę aktualizacji topki.")


@tasks.loop(time=time_send)
async def send_roleplay_poll():
    global roleplay_poll_data, roleplay_poll_message_id
    channel = bot.get_channel(ROLEPLAY_POLL_CHANNEL_ID)
    if channel:
        # Resetuj dane ankiety
        roleplay_poll_data = {"14:00": [], "15:00": [], "16:00": [], "17:00": []}
        
        embed = discord.Embed(
            title="Kiedy jutro Roleplay?",
            description="Zagłosuj na preferowaną godzinę rozpoczęcia rozgrywki.",
            color=discord.Color.purple()
        )
        embed.set_footer(text="Głosowanie kończy się o 13:00.")
        
        view = RoleplayPollView()
        message = await channel.send(embed=embed, view=view)
        roleplay_poll_message_id = message.id
        print(f"Wysłano ankietę Roleplay na kanał {channel.name}.")

@tasks.loop(time=time_announce)
async def announce_roleplay_results():
    global roleplay_poll_data, roleplay_poll_message_id
    channel = bot.get_channel(ROLEPLAY_POLL_CHANNEL_ID)
    if channel:
        # Zakończ ankietę (usuń przyciski)
        if roleplay_poll_message_id:
            try:
                message = await channel.fetch_message(roleplay_poll_message_id)
                await message.edit(view=None)
                roleplay_poll_message_id = None
            except discord.NotFound:
                print("Nie znaleziono wiadomości ankiety do edycji.")

        # Przygotuj wyniki
        embed = discord.Embed(
            title="Wyniki ankiety Roleplay",
            description="Oto wyniki głosowania:",
            color=discord.Color.gold()
        )

        total_votes = sum(len(users) for users in roleplay_poll_data.values())
        if total_votes == 0:
            embed.description = "Nikt nie wziął udziału w ankiecie."
        else:
            # Sortuj wyniki
            sorted_results = sorted(roleplay_poll_data.items(), key=lambda item: len(item[1]), reverse=True)
            
            for option, users in sorted_results:
                vote_count = len(users)
                embed.add_field(name=option, value=f"{vote_count} głosów", inline=False)
        
        await channel.send(embed=embed)
        print(f"Ogłoszono wyniki ankiety Roleplay na kanale {channel.name}.")

# --- Eventy Discord ---
@bot.event
async def on_ready():
    load_data()
    bot.add_view(RoleplayPollView())
    send_roleplay_poll.start()
    announce_roleplay_results.start()
    update_leaderboard.start()
    print(f'Zalogowano jako {bot.user}')

@bot.event
async def on_message(message):
    # Ignoruj wiadomości od samego bota i innych botów
    if message.author.bot:
        return

    user_id = str(message.author.id)

    # Inicjalizacja użytkownika w danych, jeśli nie istnieje
    if user_id not in leaderboard_data:
        leaderboard_data[user_id] = {'voice_time': 0, 'message_count': 0, 'name': message.author.name}
    elif 'name' not in leaderboard_data[user_id] or leaderboard_data[user_id]['name'] != message.author.name:
        leaderboard_data[user_id]['name'] = message.author.name

    # Zliczanie wiadomości, jeśli nie jest to komenda
    if not message.content.startswith('!'):
        if 'message_count' not in leaderboard_data[user_id]:
            leaderboard_data[user_id]['message_count'] = 0
        leaderboard_data[user_id]['message_count'] += 1
        save_data()
    
    # Przetwarzanie komend (jeśli wiadomość zaczyna się od '!')
    if message.content.startswith('!'):
        command = message.content.split(' ')[0]
        
        # Komenda !zaproszenie
        if command == '!zaproszenie':
            button = Button(label="Dołącz do nas!", style=discord.ButtonStyle.link, url=INVITE_URL)
            view = View()
            view.add_item(button)
            await message.channel.send("Kliknij przycisk, aby dołączyć do naszego serwera!", view=view)
        
        # Komendy do debugowania ankiety
        elif command == '!testpoll':
            if message.author.guild_permissions.administrator:
                await message.channel.send("Ręczne uruchamianie wysyłania ankiety...")
                await send_roleplay_poll()
        
        elif command == '!testresults':
            if message.author.guild_permissions.administrator:
                await message.channel.send("Ręczne uruchamianie ogłaszania wyników ankiety...")
                await announce_roleplay_results()
        
        elif command == '!testtopka':
            if message.author.guild_permissions.administrator:
                await message.channel.send("Ręczne uruchamianie aktualizacji topki...")
                await update_leaderboard()
@bot.event
async def on_voice_state_update(member, before, after):
    user_id = str(member.id)

    # Inicjalizacja użytkownika w danych, jeśli nie istnieje
    if user_id not in leaderboard_data:
        leaderboard_data[user_id] = {'voice_time': 0, 'message_count': 0, 'name': member.name}
    elif 'name' not in leaderboard_data[user_id] or leaderboard_data[user_id]['name'] != member.name:
        leaderboard_data[user_id]['name'] = member.name

    # Użytkownik dołączył do kanału głosowego
    if not before.channel and after.channel:
        voice_start_times[user_id] = datetime.utcnow()
        print(f"User {member.name} joined voice channel {after.channel.name}")


    # Użytkownik opuścił kanał głosowy
    elif before.channel and not after.channel:
        if user_id in voice_start_times:
            start_time = voice_start_times.pop(user_id)
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            leaderboard_data[user_id]['voice_time'] += duration
            save_data()
            print(f"User {member.name} left voice channel {before.channel.name}. Duration: {duration} seconds.")

# --- Uruchomienie Bota ---
bot.run(DISCORD_TOKEN)