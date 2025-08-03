import cloudscraper
import discord
from discord import app_commands
from discord.ext import commands
import re
import json

# ======= Configuration =======
# Input your bot token here:
BOT_TOKEN = None
with open('BotToken') as file:
    BOT_TOKEN = file.read().strip()
# Only this Discord user ID can use commands:
AUTHORIZED_USER_ID = 693869517549600768

# ======= Custom command decorator =======
def AppCommandWithAliases(tree, name, aliases=None, description=None, variableDescriptions=None, commandChoices=None, **kwargs):
    aliases = aliases or []
    variableDescriptions = variableDescriptions or {}
    commandChoices = commandChoices or {}

    if description:
        kwargs['description'] = description

    def decorator(func):
        if variableDescriptions:
            func = app_commands.describe(**variableDescriptions)(func)
        if commandChoices:
            func = app_commands.choices(**commandChoices)(func)
        func = app_commands.allowed_installs(**{"guilds": True, "users": True})(func)
        func = app_commands.allowed_contexts(**{"guilds": True, "dms": True, "private_channels": True})(func)
        tree.command(name=name, **kwargs)(func)
        for alias in aliases:
            async def wrapper(interaction, *args, **kw):
                return await func(interaction, *args, **kw)
            import functools
            functools.update_wrapper(wrapper, func)
            tree.command(name=alias, **kwargs)(wrapper)
        return func
    return decorator

# ======= Bot class =======
class Client(commands.Bot):
    def __init__(self, *, command_prefix, intents):
        super().__init__(command_prefix=command_prefix, intents=intents)

    async def on_ready(self):
        print(f"Logged in as {self.user} (ID: {self.user.id})")
        try:
            synced = await self.tree.sync()
            print(f"Synced {len(synced)} commands: {synced}")
        except Exception as e:
            print(f"Failed to sync commands: {e}")

# ======= Bot initialization =======
intents = discord.Intents.default()
client = Client(command_prefix='/', intents=intents)
scraper = cloudscraper.create_scraper()

# ======= /info command =======
@AppCommandWithAliases(
    tree=client.tree,
    name='info',
    aliases=[],
    description="Fetch last login and socials for a Hypixel player",
    variableDescriptions={'player': 'Minecraft username of the player'}
)
async def info(interaction: discord.Interaction, player: str):
    if interaction.user.id != AUTHORIZED_USER_ID:
        await interaction.response.send_message("You are not authorized to use this command.", ephemeral=True)
        return
    await interaction.response.defer()
    try:
        url = f"https://plancke.io/hypixel/player/stats/{player}"
        resp = scraper.get(url, timeout=10).text
        m_last = re.search(r"<b>\s*Last\s+login\s*:\s*</b>\s*([^<]+)", resp, re.IGNORECASE)
        last_login = m_last.group(1).strip() if m_last else "Unknown"
        socials = []
        d_m = re.search(r'swal\(".*?Discord",\s*"([^"]+)"\)', resp)
        if d_m:
            socials.append(f"**Discord**: {d_m.group(1).lstrip('.')}")
        for name, link in re.findall(r'<a\s+id="social_([^\"]+)"[^>]*href="(http[^\"]+)"', resp):
            socials.append(f"[{name.title()}]({link})")
    except Exception:
        last_login = "Unknown"
        socials = []

    embed = discord.Embed(title=f"{player}", color=0xCC99FF)
    avatar_url = f"https://crafthead.net/helm/{player}/32"
    embed.set_thumbnail(url=avatar_url)
    embed.add_field(name="Last login", value=last_login, inline=False)
    embed.add_field(name="Socials", value="\n".join(socials) if socials else "None found.", inline=False)
    await interaction.followup.send(embed=embed)

# ======= /find command =======
@AppCommandWithAliases(
    tree=client.tree,
    name='find',
    aliases=[],
    description="Find linked accounts and contacts for a Hypixel player",
    variableDescriptions={'player': 'Minecraft username of the player'}
)
async def find(interaction: discord.Interaction, player: str):
    if interaction.user.id != AUTHORIZED_USER_ID:
        await interaction.response.send_message("You are not authorized to use this command.", ephemeral=True)
        return
    await interaction.response.defer()
    try:
        resp = scraper.get(f"https://statsapi.tem.cx/player/{player}", timeout=10)
        data = resp.json()
    except Exception:
        return await interaction.followup.send(f"Failed to reach stats API for {player}.", ephemeral=True)

    left_map = {}
    for profile in data.get('profiles', []):
        for member in profile.get('members', []):
            uname = member.get('username')
            if not uname:
                continue
            left_map[uname] = left_map.get(uname, False) or bool(member.get('left', False))

    current = [u for u, left in left_map.items() if not left and u.lower() != player.lower()]
    ex_coop = [u for u, left in left_map.items() if left and u.lower() != player.lower()]
    ordered = [player] + current + ex_coop

    results = {}
    for u in ordered:
        try:
            page = scraper.get(f"https://plancke.io/hypixel/player/stats/{u}", timeout=10).text
            socials = []
            dm = re.search(r'swal\(".*?Discord",\s*"([^"]+)"\)', page)
            if dm:
                socials.append(f"**Discord**: {dm.group(1).lstrip('.')}")
            for name, link in re.findall(r'<a\s+id="social_([^\"]+)"[^>]*href="(http[^\"]+)"', page):
                socials.append(f"[{name.title()}]({link})")
            if socials:
                results[u] = socials
        except:
            continue

    embed = discord.Embed(title=f"Contacts for {player}", color=0xcc99ff)
    if not results:
        embed.description = "No contacts found for any linked usernames."
    else:
        for idx, u in enumerate(ordered):
            if u not in results and idx != 0:
                continue
            if u.lower() == player.lower():
                label = f"{u}"
            elif left_map.get(u):
                label = f"{u} ~~(ex coop)~~"
            else:
                label = f"{u} (coop)"
            embed.add_field(name=label, value="\n".join(results.get(u, [])) or "", inline=False)

    await interaction.followup.send(embed=embed)

# ======= /research command =======
@AppCommandWithAliases(
    tree=client.tree,
    name='research',
    aliases=[],
    description="Deep fetch stats and guild info for a Hypixel player",
    variableDescriptions={'player': 'Minecraft username of the player'}
)
async def research(interaction: discord.Interaction, player: str):
    if interaction.user.id != AUTHORIZED_USER_ID:
        await interaction.response.send_message("You are not authorized to use this command.", ephemeral=True)
        return
    await interaction.response.defer()

    try:
        url  = f"https://plancke.io/hypixel/player/stats/{player}"
        resp = scraper.get(url, timeout=10).text

        # Player rank (VIP, VIP+, VIP++, MVP, MVP+, MVP++)
        rank_match = re.search(
            rf"\[((?:VIP\+{{1,2}}|MVP\+{{1,2}}|VIP|MVP))\]\s*{re.escape(player)}",
            resp
        )
        player_rank = rank_match.group(1) if rank_match else "Default"

        # Core stats
        level        = re.search(r"<b>\s*Level\s*:\s*</b>\s*([\d\.]+)", resp)
        karma        = re.search(r"<b>\s*Karma\s*:\s*</b>\s*([\d,]+)", resp)
        achievements = re.search(r"<b>\s*Achievement Points\s*:\s*</b>\s*([\d,]+)", resp)
        quests       = re.search(r"<b>\s*Quests Completed\s*:\s*</b>\s*([\d,]+)", resp)
        ranks_g      = re.search(r"<b>\s*Ranks Gifted\s*:\s*</b>\s*([\d,]+)", resp)
        first_login  = re.search(r"<b>\s*First login\s*:\s*</b>\s*([^<]+)", resp)
        last_login   = re.search(r"<b>\s*Last login\s*:\s*</b>\s*([^<]+)", resp)

        level        = level.group(1) if level else "Unknown"
        karma        = karma.group(1) if karma else "Unknown"
        achievements = achievements.group(1) if achievements else "Unknown"
        quests       = quests.group(1) if quests else "Unknown"
        ranks_g      = ranks_g.group(1) if ranks_g else "Unknown"
        first_login  = first_login.group(1).strip() if first_login else "Unknown"
        last_login   = last_login.group(1).strip() if last_login else "Unknown"

        # Guild info (pure regex)
        guild_name = guild_members = guild_rank = guild_joined = None
        guild_url  = None
        block_match = re.search(
            r'<div[^>]*class="[^"]*card-box[^"]*"[^>]*>\s*<h4[^>]*>\s*Guild\s*</h4>([\s\S]*?)</div>',
            resp, re.IGNORECASE
        )
        if block_match:
            block = block_match.group(1)
            # Name & URL
            m = re.search(
                r'<b>\s*Name\s*:\s*</b>\s*<a\s+href="([^"]+)">([^<]+)</a>',
                block, re.IGNORECASE
            )
            if m:
                path, guild_name = m.groups()
                guild_url = f"https://plancke.io{path}"
            # Members
            m = re.search(r'<b>\s*Members\s*:\s*</b>\s*([\d,]+)', block, re.IGNORECASE)
            if m:
                guild_members = m.group(1).strip()
            # Rank
            m = re.search(r'<b>\s*Rank\s*:\s*</b>\s*([^<]+)', block, re.IGNORECASE)
            if m:
                guild_rank = m.group(1).strip()
            # Joined
            m = re.search(r'<b>\s*Joined\s*:\s*</b>\s*([^<]+)', block, re.IGNORECASE)
            if m:
                guild_joined = m.group(1).strip()

        # Socials
        socials = []
        d_m = re.search(r'swal\(".*?Discord",\s*"([^"]+)"\)', resp)
        if d_m:
            socials.append(f"**Discord**: {d_m.group(1).lstrip('.')}")
        for name, link in re.findall(r'<a\s+id="social_([^"]+)"[^>]*href="(http[^"]+)"', resp):
            socials.append(f"[{name.title()}]({link})")

    except Exception:
        return await interaction.followup.send("Failed to retrieve data.", ephemeral=True)

    # Build embed
    embed = discord.Embed(title=f"{player} - {player_rank}", color=0xcc99ff)
    embed.set_thumbnail(url=f"https://crafthead.net/helm/{player}/32")

    # Stats (all values in inline-code)
    embed.add_field(name="Level",        value=f"`{level}`",        inline=True)
    embed.add_field(name="Karma",        value=f"`{karma}`",        inline=True)
    embed.add_field(name="Achievements", value=f"`{achievements}`", inline=True)
    embed.add_field(name="Quests",       value=f"`{quests}`",       inline=True)
    embed.add_field(name="Ranks Gifted", value=f"`{ranks_g}`",      inline=True)
    embed.add_field(name="\u200B",       value="\u200B",            inline=True)

    # Logins (also inline-code)
    embed.add_field(name="First login", value=f"`{first_login}`", inline=True)
    embed.add_field(name="Last login",  value=f"`{last_login}`",  inline=True)



    # Guild
    if guild_name:
        embed.add_field(name="Guild", value=f"[{guild_name}]({guild_url})", inline=False)
        embed.add_field(
            name="Members / Rank / Joined",
            value=f"**{guild_members}** members — **{guild_rank}** — **{guild_joined}**",
            inline=False
        )

    # Socials
    if socials:
        embed.add_field(name="Socials", value="\n".join(socials), inline=False)

    # Lookup buttons
    view = discord.ui.View()
    view.add_item(discord.ui.Button(
        label="NameChecker",
        url=f"https://instantusername.com/?q={player}"
    ))
    view.add_item(discord.ui.Button(
        label="Laby",
        url=f"https://laby.net/@{player}"
    ))
    view.add_item(discord.ui.Button(
        label="NameMC",
        url=f"https://namemc.com/profile/{player}"
    ))

    await interaction.followup.send(embed=embed, view=view)


# ======= Run the bot =======
if __name__ == "__main__":
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise RuntimeError("Please set your BOT_TOKEN in the script before running.")
    client.run(BOT_TOKEN)









