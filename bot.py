import asyncio
import json
import os
from datetime import datetime, timedelta

from aiohttp import web
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURATION ---
PREFIX = "!"
OWNER_ID = 1289620089489854558
WHITELIST_FILE = "whitelist.json"
WARNINGS_FILE = "warnings.json"


# Helper functions for JSON storage
def load_data(file, default):
    if not os.path.exists(file):
        with open(file, "w") as f:
            json.dump(default, f, indent=4)
    with open(file, "r") as f:
        return json.load(f)


def save_data(file, data):
    with open(file, "w") as f:
        json.dump(data, f, indent=4)


whitelist = load_data(WHITELIST_FILE, {"users": [OWNER_ID]})
warnings_db = load_data(WARNINGS_FILE, {})

# Intents setup
intents = discord.Intents.all()
bot = commands.Bot(
    command_prefix=commands.when_mentioned_or(PREFIX),
    intents=intents,
    help_command=None,
)

web_started = False


async def health_handler(request):
    return web.Response(text="Bot is alive")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


# --- WHITELIST CHECK DECORATOR ---
def is_whitelisted():
    async def predicate(ctx):
        if ctx.author.id == OWNER_ID or ctx.author.id in whitelist["users"]:
            return True
        embed = discord.Embed(
            title="Access Denied",
            description="You are not authorized to operate this bot.",
            color=discord.Color.red(),
        )
        await ctx.send(embed=embed, delete_after=5)
        return False

    return commands.check(predicate)


def is_mod_or_whitelisted():
    async def predicate(ctx):
        if ctx.author.id == OWNER_ID or ctx.author.id in whitelist["users"]:
            return True

        if ctx.guild and isinstance(ctx.author, discord.Member):
            perms = ctx.author.guild_permissions
            if (
                perms.moderate_members
                or perms.manage_messages
                or perms.manage_roles
                or perms.manage_channels
            ):
                return True

        embed = discord.Embed(
            title="Access Denied",
            description="You do not have sufficient permissions to run this command.",
            color=discord.Color.red(),
        )
        await ctx.send(embed=embed, delete_after=5)
        return False

    return commands.check(predicate)


def create_log_embed(title, description, color=discord.Color.from_rgb(47, 49, 54)):
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.utcnow(),
    )
    embed.set_footer(text="Sentinel Control System")
    return embed


@bot.event
async def on_ready():
    global web_started
    print(f"Logged in as {bot.user} | Prefix: {PREFIX}")
    if not web_started:
        web_started = True
        bot.loop.create_task(start_web_server())


# --- 1. CLASSIC HELP COMMAND ---
@bot.command(name="help")
async def help_cmd(ctx):
    embed = discord.Embed(
        title="Bot Command Directory",
        description=f"Current Prefix: `{PREFIX}` | Authorized Access Only",
        color=discord.Color.gold(),
    )
    embed.add_field(
        name="Security & Whitelist",
        value="`whitelist add @user`, `whitelist remove @user`, `whitelist list`",
        inline=False,
    )
    embed.add_field(
        name="Moderation",
        value="`kick`, `ban`, `unban`, `banlist`, `bancheck`, `timeout`, `untimeout`",
        inline=False,
    )
    embed.add_field(
        name="Warnings",
        value="`warn add @user [reason]`, `warn list @user`, `warn remove @user [index]`",
        inline=False,
    )
    embed.add_field(
        name="Channel & Voice Control",
        value="`lock`, `unlock`, `purge [amount]`, `mute @user`, `unmute @user`, `deafen @user`",
        inline=False,
    )
    embed.add_field(
        name="Utility & Roles",
        value="`embed Title | Description`, `poll Question`, `role add/remove`, `nickname`, `memberinfo`",
        inline=False,
    )
    embed.set_footer(
        text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url
    )
    await ctx.send(embed=embed)


# --- 2. WHITELIST MANAGEMENT ---
@bot.group(name="whitelist", invoke_without_command=True)
@is_whitelisted()
async def whitelist_group(ctx):
    await ctx.send(
        embed=create_log_embed(
            "Whitelist Usage",
            f"`{PREFIX}whitelist add @user`\n`{PREFIX}whitelist remove @user`\n`{PREFIX}whitelist list`",
        )
    )


@whitelist_group.command(name="add")
async def wl_add(ctx, member: discord.Member):
    if ctx.author.id != OWNER_ID:
        return await ctx.send(
            embed=create_log_embed(
                "Owner Only",
                "Only the Bot Owner can modify the whitelist.",
                discord.Color.red(),
            )
        )
    if member.id not in whitelist["users"]:
        whitelist["users"].append(member.id)
        save_data(WHITELIST_FILE, whitelist)
    await ctx.send(
        embed=create_log_embed(
            "Whitelist Updated",
            f"{member.mention} has been granted bot access.",
            discord.Color.green(),
        )
    )


@whitelist_group.command(name="remove")
async def wl_remove(ctx, member: discord.Member):
    if ctx.author.id != OWNER_ID:
        return await ctx.send(
            embed=create_log_embed(
                "Owner Only",
                "Only the Bot Owner can modify the whitelist.",
                discord.Color.red(),
            )
        )
    if member.id in whitelist["users"] and member.id != OWNER_ID:
        whitelist["users"].remove(member.id)
        save_data(WHITELIST_FILE, whitelist)
    await ctx.send(
        embed=create_log_embed(
            "Whitelist Updated",
            f"{member.mention} has been removed from the whitelist.",
            discord.Color.orange(),
        )
    )


@whitelist_group.command(name="list")
async def wl_list(ctx):
    users = [f"<@{uid}> (`{uid}`)" for uid in whitelist["users"]]
    await ctx.send(embed=create_log_embed("Authorized Users", "\n".join(users)))


# --- 3. CUSTOM EMBED MAKER ---
@bot.command(name="embed")
@is_mod_or_whitelisted()
async def make_embed(ctx, *, content: str):
    # Format: !embed Title | Description
    if "|" in content:
        title, desc = content.split("|", 1)
    else:
        title, desc = "Announcement", content
    embed = discord.Embed(
        title=title.strip(),
        description=desc.strip(),
        color=discord.Color.blurple(),
        timestamp=datetime.utcnow(),
    )
    embed.set_footer(
        text=f"Sent by {ctx.author.display_name}",
        icon_url=ctx.author.display_avatar.url,
    )
    await ctx.message.delete()
    await ctx.send(embed=embed)


# --- 4. MODERATION EXAMPLES (Kick, Ban, Timeout, Purge, Lock) ---
@bot.command(name="kick")
@is_whitelisted()
async def kick_member(ctx, member: discord.Member, *, reason="No reason provided"):
    await member.kick(reason=reason)
    await ctx.send(
        embed=create_log_embed(
            "Member Kicked",
            f"**User:** {member}\n**Reason:** {reason}\n**Moderator:** {ctx.author.mention}",
            discord.Color.orange(),
        )
    )


@bot.command(name="ban")
@is_whitelisted()
async def ban_member(ctx, member: discord.Member, *, reason="No reason provided"):
    await member.ban(reason=reason)
    await ctx.send(
        embed=create_log_embed(
            "Member Banned",
            f"**User:** {member}\n**Reason:** {reason}\n**Moderator:** {ctx.author.mention}",
            discord.Color.red(),
        )
    )


@bot.command(name="timeout")
@is_mod_or_whitelisted()
async def timeout_member(
    ctx, member: discord.Member, minutes: int, *, reason="No reason provided"
):
    duration = timedelta(minutes=minutes)
    await member.timeout(duration, reason=reason)
    await ctx.send(
        embed=create_log_embed(
            "Member Timed Out",
            f"**User:** {member.mention}\n**Duration:** {minutes} mins\n**Reason:** {reason}",
            discord.Color.gold(),
        )
    )


@bot.command(name="purge")
@is_mod_or_whitelisted()
async def purge_msgs(ctx, amount: int):
    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(
        embed=create_log_embed(
            "Messages Purged",
            f"Cleared `{len(deleted) - 1}` messages.",
            discord.Color.green(),
        ),
        delete_after=4,
    )


@bot.command(name="lock")
@is_mod_or_whitelisted()
async def lock_channel(ctx):
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send(
        embed=create_log_embed(
            "Channel Locked",
            f"{ctx.channel.mention} has been locked for members.",
            discord.Color.red(),
        )
    )


@bot.command(name="unlock")
@is_mod_or_whitelisted()
async def unlock_channel(ctx):
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=True)
    await ctx.send(
        embed=create_log_embed(
            "Channel Unlocked",
            f"{ctx.channel.mention} is now open.",
            discord.Color.green(),
        )
    )


@bot.command(name="role")
@is_mod_or_whitelisted()
async def role_toggle(ctx, member: discord.Member, *, role_query: str):
    target_role = None
    cleaned = role_query.strip()

    # Resolve by @Role mention, Role ID, or case-insensitive role name
    if cleaned.startswith("<@&") and cleaned.endswith(">"):
        role_id = cleaned[3:-1]
        if role_id.isdigit():
            target_role = ctx.guild.get_role(int(role_id))
    elif cleaned.isdigit():
        target_role = ctx.guild.get_role(int(cleaned))

    if target_role is None:
        target_role = discord.utils.find(
            lambda r: r.name.lower() == cleaned.lower(), ctx.guild.roles
        )

    if target_role is None:
        embed = discord.Embed(
            title="Role Not Found",
            description=f"No role matching **{cleaned}** was found in this server.",
            color=discord.Color.red(),
        )
        await ctx.send(embed=embed, delete_after=6)
        return

    if ctx.guild.me.top_role <= target_role:
        embed = discord.Embed(
            title="Hierarchy Error",
            description=(
                f"My highest role must be placed above **{target_role.name}** to"
                " manage it."
            ),
            color=discord.Color.red(),
        )
        await ctx.send(embed=embed, delete_after=6)
        return

    try:
        if target_role in member.roles:
            await member.remove_roles(
                target_role, reason=f"Role toggled by {ctx.author}"
            )
            await ctx.send(
                embed=create_log_embed(
                    "Role Removed",
                    f"**User:** {member.mention}\n**Role:**"
                    f" {target_role.mention}\n**Moderator:** {ctx.author.mention}",
                    discord.Color.orange(),
                )
            )
        else:
            await member.add_roles(
                target_role, reason=f"Role toggled by {ctx.author}"
            )
            await ctx.send(
                embed=create_log_embed(
                    "Role Added",
                    f"**User:** {member.mention}\n**Role:**"
                    f" {target_role.mention}\n**Moderator:** {ctx.author.mention}",
                    discord.Color.green(),
                )
            )
    except discord.Forbidden:
        embed = discord.Embed(
            title="Missing Permissions",
            description="I do not have permission to assign or remove that role.",
            color=discord.Color.red(),
        )
        await ctx.send(embed=embed, delete_after=6)


@bot.command(name="nick", aliases=["nickname", "setnick"])
@is_whitelisted()
async def nick(ctx, member: discord.Member, *, new_nick: str | None = None):
    """Change or reset a member's nickname."""
    if ctx.guild is None or ctx.guild.me is None:
        return

    if not ctx.guild.me.guild_permissions.manage_nicknames:
        return await ctx.send(
            embed=discord.Embed(
                title="Missing Permission",
                description="I need the **Manage Nicknames** permission to change nicknames.",
                color=discord.Color.red(),
            )
        )

    if (
        member.id != ctx.guild.owner_id
        and ctx.guild.me.top_role <= member.top_role
    ):
        return await ctx.send(
            embed=discord.Embed(
                title="Role Hierarchy Error",
                description="I cannot change the nickname of a member with an equal or higher role.",
                color=discord.Color.red(),
            )
        )

    if (
        member.id != ctx.author.id
        and ctx.author.id != ctx.guild.owner_id
        and ctx.author.top_role <= member.top_role
    ):
        return await ctx.send(
            embed=discord.Embed(
                title="Permission Denied",
                description="You cannot change the nickname of someone with an equal or higher role.",
                color=discord.Color.red(),
            )
        )

    try:
        await member.edit(nick=new_nick, reason=f"Nickname updated by {ctx.author}")
    except discord.Forbidden:
        return await ctx.send(
            embed=discord.Embed(
                title="Action Forbidden",
                description="Discord blocked this nickname change.",
                color=discord.Color.red(),
            )
        )
    except discord.HTTPException as exc:
        return await ctx.send(
            embed=discord.Embed(
                title="Update Failed",
                description=f"Could not update nickname: `{exc}`",
                color=discord.Color.red(),
            )
        )

    action_text = (
        f"set to **{new_nick}**" if new_nick else "reset to default username"
    )
    await ctx.send(
        embed=discord.Embed(
            title="Nickname Updated",
            description=f"{member.mention}'s nickname has been {action_text}.",
            color=discord.Color.green(),
        )
    )


# Active broadcast task state
is_broadcasting = False
MAX_MESSAGES = 1000


@bot.command(name="spm", aliases=["broadcast"])
@is_whitelisted()
async def spm(ctx, count: int, *, message: str):
    global is_broadcasting

    if count < 1 or count > MAX_MESSAGES:
        embed = discord.Embed(
            title="Invalid Count",
            description=f"Please enter a count between **1** and **{MAX_MESSAGES}**.",
            color=discord.Color.red(),
        )
        await ctx.send(embed=embed)
        return

    if is_broadcasting:
        embed = discord.Embed(
            title="Task In Progress",
            description=(
                "A message sequence is already running. Use"
                f" `{PREFIX}stopspm` to halt it first."
            ),
            color=discord.Color.orange(),
        )
        await ctx.send(embed=embed)
        return

    is_broadcasting = True

    try:
        await ctx.message.delete()
    except (discord.Forbidden, discord.HTTPException):
        pass

    status_embed = discord.Embed(
        title="Sequence Started",
        description=(
            f"Sending **{count}** message(s). Use `{PREFIX}stopspm` to stop."
        ),
        color=discord.Color.blurple(),
    )
    status_msg = await ctx.send(embed=status_embed)

    sent_count = 0
    try:
        for _ in range(count):
            if not is_broadcasting:
                break
            await ctx.send(message)
            sent_count += 1
            await asyncio.sleep(0.1)
    except discord.HTTPException as e:
        error_embed = discord.Embed(
            title="Delivery Interrupted",
            description=f"Stopped after **{sent_count}** message(s): `{e}`",
            color=discord.Color.red(),
        )
        await ctx.send(embed=error_embed, delete_after=10)
    finally:
        is_broadcasting = False
        try:
            await status_msg.delete()
        except (discord.Forbidden, discord.HTTPException):
            pass

        done_embed = discord.Embed(
            title="Sequence Completed",
            description=f"Total messages delivered: **{sent_count}/{count}**.",
            color=discord.Color.green(),
        )
        await ctx.send(embed=done_embed, delete_after=8)


@bot.command(name="stopspm", aliases=["stopbroadcast"])
@is_whitelisted()
async def stopspm(ctx):
    global is_broadcasting

    if not is_broadcasting:
        await ctx.send("No active sequence is currently running.", delete_after=4)
        return

    is_broadcasting = False
    await ctx.send("Stopping active sequence...", delete_after=4)


token = os.getenv("DISCORD_BOT_TOKEN")
if not token:
    raise RuntimeError("DISCORD_BOT_TOKEN environment variable is not set.")

bot.run(token)
