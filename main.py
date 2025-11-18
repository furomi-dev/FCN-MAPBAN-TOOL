# mapban_bot_complete.py
import discord
from discord.ext import commands
from discord.ui import View, Button, Modal, TextInput
from typing import List, Dict, Optional
import random
import json
import os
from datetime import datetime, timedelta

# ===== 設定管理 =====
def load_config():
    """config.jsonから設定を読み込み"""
    config_file = "config.json"
    default_config = {
        "discord_token": None,
        "admin_channel_id": None,
        "category_name": "🎯 対戦マッチ",
        "text_channel_prefix": "🆚match-",
        "auto_create_channels": True
    }
    
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                user_config = json.load(f)
                # ユーザー設定でデフォルトを上書き
                default_config.update(user_config)
                print("✅ config.jsonを読み込みました")
        except Exception as e:
            print(f"❌ config.jsonの読み込みに失敗: {e}")
            print("⚠️ デフォルト設定を使用します")
    else:
        print("❌ config.jsonが見つかりません")
        print("📝 設定ファイルを作成します...")
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, ensure_ascii=False, indent=2)
            print("✅ config.jsonを作成しました")
            print("🔧 設定を編集してから再度起動してください")
        except Exception as e:
            print(f"❌ config.jsonの作成に失敗: {e}")
    
    return default_config

# 設定を読み込み
CONFIG = load_config()

# ===== Bot設定 =====
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# ===== ファイルパス =====
LICENSE_FILE = "license.json"
MATCH_DATA_FILE = "match_data.json"
TEAM_DATA_FILE = "team_data.json"

# ===== 設定 =====
SETTINGS = {
    "admin_channel_id": CONFIG.get("admin_channel_id"),
    "category_name": CONFIG.get("category_name", "🎯 対戦マッチ"),
    "text_channel_prefix": CONFIG.get("text_channel_prefix", "🆚match-"),
    "auto_create_channels": CONFIG.get("auto_create_channels", True)
}

# ===== データ管理関数 =====
def load_license():
    if os.path.exists(LICENSE_FILE):
        try:
            with open(LICENSE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"activated": False, "key": None, "expires": None}
    return {"activated": False, "key": None, "expires": None}

def save_license(license_data):
    with open(LICENSE_FILE, 'w', encoding='utf-8') as f:
        json.dump(license_data, f, ensure_ascii=False, indent=2)

def load_match_data():
    if os.path.exists(MATCH_DATA_FILE):
        try:
            with open(MATCH_DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"matches": []}
    return {"matches": []}

def save_match_data(match_data):
    with open(MATCH_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(match_data, f, ensure_ascii=False, indent=2)

def load_team_data():
    if os.path.exists(TEAM_DATA_FILE):
        try:
            with open(TEAM_DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"teams": {}, "current_matches": {}}
    return {"teams": {}, "current_matches": {}}

def save_team_data(team_data):
    with open(TEAM_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(team_data, f, ensure_ascii=False, indent=2)

def is_license_valid():
    license_data = load_license()
    if not license_data.get("activated"):
        return False
    
    expires = license_data.get("expires")
    if expires:
        try:
            expiry_date = datetime.fromisoformat(expires)
            return datetime.now() < expiry_date
        except:
            return False
    
    return True

# ===== チーム管理 =====
TEAM_COLORS = {
    "red": 0xff0000, "blue": 0x0000ff, "green": 0x00ff00,
    "yellow": 0xffff00, "purple": 0x800080, "orange": 0xffa500,
    "pink": 0xff69b4, "cyan": 0x00ffff, "random": 0x3498db
}

# データ読み込み
team_data = load_team_data()
TEAMS = team_data["teams"]
CURRENT_MATCHES = team_data.get("current_matches", {})

MAPS = ["カフェ", "クラブハウス", "山荘", "ラボ", "アジト", "国境", "高層ビル", "銀行", "領事館"]

def make_sequence():
    T1, T2 = "TEAM1", "TEAM2"
    return [
        {"actor": T1, "action": "ban"},
        {"actor": T2, "action": "ban"},
        {"actor": T1, "action": "ban"},
        {"actor": T2, "action": "ban"},
        {"actor": T1, "action": "ban"},
        {"actor": T2, "action": "ban"},
        {"actor": T1, "action": "ban"},
        {"actor": T2, "action": "ban"},
        {"actor": T1, "action": "decider"},
        {"actor": T2, "action": "decider"},
    ]

sessions: Dict[int, "MapBanSession"] = {}

# ===== チャンネル管理クラス =====
class ChannelManager:
    def __init__(self, bot):
        self.bot = bot
    
    async def create_match_channels(self, guild, team1, team2, round_name=None):
        """対戦用チャンネルを作成"""
        try:
            # カテゴリを探すまたは作成
            category = await self.get_or_create_category(guild)
            
            # チャンネル名を生成
            if round_name:
                channel_name = f"{SETTINGS['text_channel_prefix']}{round_name}-{team1}-vs-{team2}"
            else:
                channel_name = f"{SETTINGS['text_channel_prefix']}{team1}-vs-{team2}"
            channel_name = channel_name.replace(" ", "-").lower()[:100]
            
            # テキストチャンネルを作成
            text_channel = await guild.create_text_channel(
                name=channel_name,
                category=category,
                topic=f"🎯 {team1} vs {team2}" + (f" - {round_name}" if round_name else ""),
                reason=f"自動生成: {team1} vs {team2}"
            )
            
            # チームロールを取得
            team1_role = guild.get_role(TEAMS[team1]["role_id"])
            team2_role = guild.get_role(TEAMS[team2]["role_id"])
            
            # チャンネル権限を設定
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(read_messages=False),
                guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True),
                team1_role: discord.PermissionOverwrite(read_messages=True, send_messages=True),
                team2_role: discord.PermissionOverwrite(read_messages=True, send_messages=True)
            }
            
            await text_channel.edit(overwrites=overwrites)
            
            return text_channel
            
        except Exception as e:
            print(f"チャンネル作成エラー: {e}")
            return None
    
    async def get_or_create_category(self, guild):
        """カテゴリを取得または作成"""
        # 既存のカテゴリを探す
        for category in guild.categories:
            if category.name == SETTINGS["category_name"]:
                return category
        
        # 新規作成
        return await guild.create_category(SETTINGS["category_name"])
    
    async def send_match_announcement(self, admin_channel, match_channel, team1, team2, round_name=None):
        """マッチ開始アナウンスを送信"""
        team1_data = TEAMS[team1]
        team2_data = TEAMS[team2]
        team1_role = admin_channel.guild.get_role(team1_data["role_id"])
        team2_role = admin_channel.guild.get_role(team2_data["role_id"])
        
        title = "🎯 新しい対戦が作成されました！"
        if round_name:
            title = f"🎯 {round_name} の対戦が作成されました！"
        
        embed = discord.Embed(
            title=title,
            description=f"**{team1}** 🆚 **{team2}**",
            color=0x00ff00,
            timestamp=datetime.now()
        )
        
        embed.add_field(name="対戦チャンネル", value=match_channel.mention, inline=True)
        embed.add_field(name="チーム1", value=team1_role.mention if team1_role else team1, inline=True)
        embed.add_field(name="チーム2", value=team2_role.mention if team2_role else team2, inline=True)
        
        if round_name:
            embed.add_field(name="ラウンド", value=round_name, inline=True)
        
        embed.add_field(
            name="次のステップ",
            value=f"1. {match_channel.mention} に移動\n2. `!mapban start` でMapBan開始\n3. 試合後 `!result` で結果登録",
            inline=False
        )
        
        # 運営チャンネルに通知
        await admin_channel.send(embed=embed)
        
        # 対戦チャンネルにも通知
        match_title = f"🎯 {team1} vs {team2}"
        if round_name:
            match_title = f"🎯 {round_name} - {team1} vs {team2}"
            
        match_embed = discord.Embed(
            title=match_title,
            description="対戦チャンネルへようこそ！",
            color=0x3498db
        )
        
        match_embed.add_field(
            name="MapBan開始",
            value="`!mapban start` を入力してMapBanを開始してください",
            inline=False
        )
        
        match_embed.add_field(
            name="チームメンバー",
            value=f"{team1_role.mention if team1_role else team1} と {team2_role.mention if team2_role else team2} のメンバーのみ操作可能です",
            inline=False
        )
        
        await match_channel.send(embed=match_embed)
        await match_channel.send("🎯 **MapBanを開始するには `!mapban start` を入力してください**")

# チャンネルマネージャーを初期化
channel_manager = None

# ===== MapBanセッションクラス =====
class MapBanSession:
    def __init__(self, channel: discord.TextChannel, team1: str, team2: str, round_name: str = None):
        self.channel = channel
        self.team1 = team1
        self.team2 = team2
        self.round_name = round_name
        self.maps: List[str] = MAPS.copy()
        self.banned: List[str] = []
        self.decider_maps: List[str] = []
        self.side_choices: List[str] = []
        self.seq = make_sequence()
        self.step = 0
        self.last_decider_map: Optional[str] = None
        self.current_actor_team = None
        self.completed = False
        self.mapban_result = None

    def current_step(self):
        if self.step < len(self.seq):
            step = self.seq[self.step]
            self.current_actor_team = self.team1 if step["actor"] == "TEAM1" else self.team2
            return step
        return None

    def actor_name(self, actor_code: str):
        return self.team1 if actor_code=="TEAM1" else self.team2

    def actor_color(self, actor_code: str):
        team1_data = TEAMS.get(self.team1, {})
        team2_data = TEAMS.get(self.team2, {})
        return team1_data.get("color", 0x3498db) if actor_code=="TEAM1" else team2_data.get("color", 0xe67e22)

    def is_finished(self):
        return self.step >= len(self.seq)

    def available_maps(self):
        return [m for m in self.maps if m not in self.banned and m not in self.decider_maps]

    def advance(self):
        self.step += 1

    def can_interact(self, user_roles):
        if not self.current_actor_team:
            return False
        
        team_data = TEAMS.get(self.current_actor_team, {})
        team_role_id = team_data.get("role_id")
        if not team_role_id:
            return False
        
        team_role = self.channel.guild.get_role(team_role_id)
        return team_role in user_roles if team_role else False

# ===== 結果登録用モーダル =====
class ResultModal(Modal):
    def __init__(self, session: MapBanSession):
        super().__init__(title="試合結果を登録")
        self.session = session
        
        self.winner = TextInput(
            label="勝ったチーム",
            placeholder=f"{session.team1} または {session.team2}",
            required=True
        )
        self.add_item(self.winner)
        
        self.score = TextInput(
            label="スコア",
            placeholder="例: 7-5",
            required=True
        )
        self.add_item(self.score)

    async def on_submit(self, interaction: discord.Interaction):
        await record_match_result(interaction, self.session, self.winner.value, self.score.value)

# ===== ビュークラス =====
class MapButtonsView(View):
    def __init__(self, sess: MapBanSession, action_type: str):
        super().__init__(timeout=60.0)
        self.sess = sess
        self.action_type = action_type
        for m in sess.available_maps():
            btn = Button(label=m, style=discord.ButtonStyle.secondary)
            btn.callback = self.make_cb(m)
            self.add_item(btn)

    def make_cb(self, map_name):
        async def cb(interaction: discord.Interaction):
            if not is_license_valid():
                await interaction.response.send_message(
                    "❌ ライセンスが無効です。`!activate` コマンドでアクティベートしてください。", 
                    ephemeral=True
                )
                return

            if not self.sess.can_interact(interaction.user.roles):
                await interaction.response.send_message(
                    f"❌ 現在は **{self.sess.current_actor_team}** のターンです", 
                    ephemeral=True
                )
                return

            sess = self.sess
            step = sess.current_step()
            if not step:
                await interaction.response.send_message("終了しています。", ephemeral=True)
                return

            actor = sess.actor_name(step["actor"])
            color = sess.actor_color(step["actor"])

            if step["action"]=="ban" and self.action_type=="ban":
                sess.banned.append(map_name)
                sess.advance()
                embed = discord.Embed(description=f"{actor} → **{map_name}** BAN", color=color)
                next_step = sess.current_step()
                if next_step:
                    await interaction.response.send_message(embed=embed, view=MapButtonsView(sess, "ban" if next_step["action"]=="ban" else "decider"))
                else:
                    await interaction.response.send_message(embed=embed)

            elif step["action"]=="decider" and self.action_type=="decider":
                sess.decider_maps.append(map_name)
                sess.last_decider_map = map_name
                sess.advance()
                await interaction.response.send_message(
                    f"{actor} は **{map_name}** の攻防を選択してください",
                    view=SideView(sess, actor, map_name, decider=False)
                )
            else:
                await interaction.response.send_message("無効です。", ephemeral=True)
        return cb

class SideView(View):
    def __init__(self, sess, actor, map_name, decider=False):
        super().__init__(timeout=60.0)
        self.sess = sess
        self.actor = actor
        self.map_name = map_name
        self.decider = decider
        self.allowed_team = actor

        if not decider:
            for label, style in [("攻撃", discord.ButtonStyle.primary), ("防衛", discord.ButtonStyle.danger)]:
                btn = Button(label=f"{label}", style=style)
                btn.callback = self.make_cb(label)
                self.add_item(btn)
        else:
            for label, style in [("延長攻撃", discord.ButtonStyle.primary), ("延長防衛", discord.ButtonStyle.danger)]:
                btn = Button(label=f"{label}", style=style)
                btn.callback = self.make_cb(label)
                self.add_item(btn)

    def can_interact(self, user_roles, guild):
        team_data = TEAMS.get(self.allowed_team, {})
        team_role_id = team_data.get("role_id")
        if not team_role_id:
            return False
        
        team_role = guild.get_role(team_role_id)
        return team_role in user_roles if team_role else False

    def make_cb(self, side_str):
        async def cb(inter):
            if not is_license_valid():
                await inter.response.send_message(
                    "❌ ライセンスが無効です。`!activate` コマンドでアクティベートしてください。", 
                    ephemeral=True
                )
                return

            if not self.can_interact(inter.user.roles, inter.guild):
                await inter.response.send_message(
                    f"❌ {self.allowed_team} のメンバーののみ選択できます", 
                    ephemeral=True
                )
                return

            self.sess.side_choices.append(f"{self.actor} @ {self.map_name} → {side_str}")
            self.sess.advance()
            await inter.response.send_message(f"{self.actor} が **{side_str}** を選択しました。")

            if side_str in ["攻撃", "防衛"]:
                other = self.sess.team2 if self.actor==self.sess.team1 else self.sess.team1
                await self.sess.channel.send(f"{other} は延長攻防を選択してください", view=SideView(self.sess, other, self.map_name, decider=True))
            else:
                await self.sess.channel.send("MapBanが完了しました！", view=CompleteView(self.sess))
        return cb

class CompleteView(View):
    def __init__(self, sess):
        super().__init__(timeout=None)
        self.sess = sess
        
        complete_btn = Button(label="✅ MAPBAN完了", style=discord.ButtonStyle.success)
        complete_btn.callback = self.make_complete_cb()
        self.add_item(complete_btn)
        
        result_btn = Button(label="🏆 結果を登録", style=discord.ButtonStyle.primary)
        result_btn.callback = self.make_result_cb()
        self.add_item(result_btn)
        
        cleanup_btn = Button(label="🗑️ セッション終了", style=discord.ButtonStyle.danger)
        cleanup_btn.callback = self.make_cleanup_cb()
        self.add_item(cleanup_btn)

    def make_complete_cb(self):
        async def cb(inter):
            embed = discord.Embed(title="✅ MAPBAN 完了", color=0x2ecc71)
            embed.add_field(name="BANされたマップ", value=", ".join(self.sess.banned) or "なし", inline=False)
            embed.add_field(name="DECIDERマップ", value=", ".join(self.sess.decider_maps) or "なし", inline=False)
            embed.add_field(name="攻防選択", value="\n".join(self.sess.side_choices) or "-", inline=False)
            
            self.sess.completed = True
            self.sess.mapban_result = {
                "banned": self.sess.banned.copy(),
                "decider_maps": self.sess.decider_maps.copy(),
                "side_choices": self.sess.side_choices.copy()
            }
            
            for item in self.children:
                if item.label != "🏆 結果を登録":
                    item.disabled = True
            
            await inter.response.edit_message(view=self)
            await inter.followup.send(embed=embed)
        return cb

    def make_result_cb(self):
        async def cb(inter):
            modal = ResultModal(self.sess)
            await inter.response.send_modal(modal)
        return cb

    def make_cleanup_cb(self):
        async def cb(inter):
            channel_id = self.sess.channel.id
            if channel_id in sessions:
                del sessions[channel_id]
            if channel_id in CURRENT_MATCHES:
                del CURRENT_MATCHES[channel_id]
                save_team_data({"teams": TEAMS, "current_matches": CURRENT_MATCHES})
            
            await inter.response.send_message("🗑️ セッションを終了しました")
        return cb

# ===== 結果通知機能 =====
async def send_result_notification(match_data):
    """運営チャンネルに結果通知を送信"""
    if not SETTINGS["admin_channel_id"]:
        return
    
    try:
        admin_channel = bot.get_channel(SETTINGS["admin_channel_id"])
        if not admin_channel:
            print("❌ 運営チャンネルが見つかりません")
            return
        
        team1 = match_data["team1"]
        team2 = match_data["team2"]
        winner = match_data["winner"]
        score = match_data["score"]
        round_name = match_data.get("round_name")
        
        # チームデータを取得
        team1_data = TEAMS.get(team1, {})
        team2_data = TEAMS.get(team2, {})
        team1_role = admin_channel.guild.get_role(team1_data.get("role_id", 0))
        team2_role = admin_channel.guild.get_role(team2_data.get("role_id", 0))
        
        title = "🏆 試合結果が登録されました！"
        if round_name:
            title = f"🏆 {round_name} の結果が登録されました！"
        
        embed = discord.Embed(
            title=title,
            description=f"**{team1}** 🆚 **{team2}**",
            color=0x00ff00,
            timestamp=datetime.now()
        )
        
        # 勝者を強調表示
        embed.add_field(name="🎉 勝者", value=f"**{winner}**", inline=True)
        embed.add_field(name="📊 スコア", value=f"**{score}**", inline=True)
        embed.add_field(name="⏰ 日時", value=match_data["date"], inline=True)
        
        # ラウンド情報がある場合は表示
        if round_name:
            embed.add_field(name="🏅 ラウンド", value=round_name, inline=True)
        
        # チーム情報
        embed.add_field(
            name="👥 対戦チーム", 
            value=f"{team1_role.mention if team1_role else team1} vs {team2_role.mention if team2_role else team2}",
            inline=False
        )
        
        # チャンネル情報
        embed.add_field(name="📝 登録者", value=match_data["recorded_by"], inline=True)
        embed.add_field(name="💬 チャンネル", value=match_data["channel"], inline=True)
        
        # DECIDERマップがある場合は表示
        if match_data.get("mapban_result") and match_data["mapban_result"]["decider_maps"]:
            decider_maps = match_data["mapban_result"]["decider_maps"]
            embed.add_field(
                name="🎯 DECIDERマップ", 
                value=", ".join(decider_maps), 
                inline=False
            )
        
        # 試合詳細へのリンク（該当チャンネルがある場合）
        match_channel = discord.utils.get(admin_channel.guild.channels, name=match_data["channel"])
        if match_channel:
            embed.add_field(
                name="🔗 試合詳細", 
                value=f"[チャンネルを開く](https://discord.com/channels/{admin_channel.guild.id}/{match_channel.id})",
                inline=True
            )
        
        embed.set_footer(text="MapBan Bot - 自動通知")
        
        await admin_channel.send(embed=embed)
        
        # 勝者のチームロールにメンション（オプション）
        winner_role = team1_role if winner == team1 else team2_role
        if winner_role:
            mention_msg = f"🎉 おめでとうございます！ {winner_role.mention} の勝利です！"
            await admin_channel.send(mention_msg)
            
    except Exception as e:
        print(f"❌ 結果通知の送信に失敗: {e}")

# ===== 結果登録関数 =====
async def record_match_result(interaction, session, winner, score):
    if winner not in [session.team1, session.team2]:
        await interaction.response.send_message(
            f"❌ 勝者は {session.team1} または {session.team2} である必要があります", 
            ephemeral=True
        )
        return
    
    if "-" not in score:
        await interaction.response.send_message("❌ スコアは '7-5' のような形式で入力してください", ephemeral=True)
        return
    
    try:
        score1, score2 = map(int, score.split("-"))
    except ValueError:
        await interaction.response.send_message("❌ スコアは数字で入力してください（例: 7-5）", ephemeral=True)
        return
    
    # ラウンド情報を取得
    channel_match = CURRENT_MATCHES.get(session.channel.id)
    round_name = channel_match.get("round_name") if channel_match else None
    
    # 試合データを作成
    match_data = {
        "team1": session.team1,
        "team2": session.team2,
        "winner": winner,
        "score": score,
        "date": datetime.now().strftime("%Y/%m/%d %H:%M"),
        "recorded_by": interaction.user.name,
        "channel": session.channel.name,
        "mapban_result": session.mapban_result,
        "round_name": round_name
    }
    
    data = load_match_data()
    data["matches"].append(match_data)
    save_match_data(data)
    
    embed = discord.Embed(title="🏆 試合結果登録完了", color=0x00ff00)
    embed.add_field(name="勝者", value=winner, inline=True)
    embed.add_field(name="スコア", value=score, inline=True)
    embed.add_field(name="日時", value=match_data["date"], inline=True)
    embed.add_field(name="チャンネル", value=session.channel.mention, inline=True)
    
    if round_name:
        embed.add_field(name="ラウンド", value=round_name, inline=True)
    
    # DECIDERマップのみ表示
    if session.mapban_result and session.mapban_result["decider_maps"]:
        decider_text = ", ".join(session.mapban_result["decider_maps"])
        embed.add_field(name="DECIDERマップ", value=decider_text, inline=False)
    
    await interaction.response.send_message(embed=embed)
    
    # 運営チャンネルに通知を送信
    await send_result_notification(match_data)
    
    # 結果登録後にセッションをクリーンアップ
    channel_id = session.channel.id
    if channel_id in sessions:
        del sessions[channel_id]
    if channel_id in CURRENT_MATCHES:
        del CURRENT_MATCHES[channel_id]
        save_team_data({"teams": TEAMS, "current_matches": CURRENT_MATCHES})

# ===== コマンド定義 =====
@bot.command(name="activate")
@commands.has_permissions(administrator=True)
async def activate_cmd(ctx, license_key: str):
    """ライセンスを有効化"""
    if license_key.startswith("MB_"):
        expiry_date = datetime.now() + timedelta(days=30)
        license_data = {
            "activated": True,
            "key": license_key,
            "expires": expiry_date.isoformat(),
            "activated_at": datetime.now().isoformat(),
            "activated_by": ctx.author.name,
            "guild_id": ctx.guild.id
        }
        save_license(license_data)
        
        embed = discord.Embed(title="✅ ライセンスアクティベート完了", color=0x00ff00)
        embed.add_field(name="有効期限", value=expiry_date.strftime("%Y年%m月%d日"), inline=True)
        embed.add_field(name="残り日数", value="30日間", inline=True)
        await ctx.send(embed=embed)
    else:
        await ctx.send("❌ 無効なライセンスキーです")

@bot.command(name="license")
async def license_cmd(ctx):
    """ライセンス情報を表示"""
    license_data = load_license()
    
    if license_data.get("activated"):
        expires = datetime.fromisoformat(license_data["expires"])
        remaining = (expires - datetime.now()).days
        
        embed = discord.Embed(title="📄 ライセンス情報", color=0x3498db)
        embed.add_field(name="ステータス", value="✅ アクティベート済み", inline=True)
        embed.add_field(name="残り日数", value=f"{remaining}日", inline=True)
        embed.add_field(name="有効期限", value=expires.strftime("%Y/%m/%d"), inline=True)
    else:
        embed = discord.Embed(title="📄 ライセンス情報", color=0xff0000)
        embed.add_field(name="ステータス", value="❌ 未アクティベート", inline=True)
        embed.add_field(name="アクティベート", value="`!activate ライセンスキー`", inline=True)
    
    await ctx.send(embed=embed)

@bot.command(name="createteam")
async def createteam_cmd(ctx, team_name: str, color: str = "random"):
    """新しいチームを作成"""
    if team_name in TEAMS:
        await ctx.send("❌ そのチーム名は既に存在します")
        return
    
    if color in TEAM_COLORS:
        role_color = TEAM_COLORS[color]
    else:
        role_color = random.choice([c for c in TEAM_COLORS.values() if c != "random"])
    
    try:
        team_role = await ctx.guild.create_role(
            name=team_name,
            color=discord.Color(role_color),
            mentionable=True
        )
        
        TEAMS[team_name] = {
            "role_id": team_role.id,
            "color": role_color,
            "members": [],
            "created_by": ctx.author.name,
            "created_at": datetime.now().isoformat()
        }
        save_team_data({"teams": TEAMS, "current_matches": CURRENT_MATCHES})
        
        embed = discord.Embed(
            title="✅ チーム作成完了",
            description=f"チーム **{team_name}** を作成しました",
            color=role_color
        )
        embed.add_field(name="ロール", value=team_role.mention)
        embed.add_field(name="参加コマンド", value=f"`!join {team_name}`")
        await ctx.send(embed=embed)
        
    except discord.Forbidden:
        await ctx.send("❌ Botにロール管理権限がありません")

@bot.command(name="join")
async def join_cmd(ctx, team_name: str):
    """チームに参加"""
    if team_name not in TEAMS:
        await ctx.send("❌ そのチームは存在しません")
        return
    
    team_data = TEAMS[team_name]
    team_role_id = team_data["role_id"]
    team_role = ctx.guild.get_role(team_role_id)
    
    if not team_role:
        await ctx.send("❌ チームロールが見つかりません")
        return
    
    try:
        for other_team_name, other_team_data in TEAMS.items():
            other_role_id = other_team_data["role_id"]
            other_role = ctx.guild.get_role(other_role_id)
            if other_role and other_role in ctx.author.roles:
                await ctx.author.remove_roles(other_role)
                if ctx.author.id in other_team_data["members"]:
                    other_team_data["members"].remove(ctx.author.id)
        
        await ctx.author.add_roles(team_role)
        if ctx.author.id not in team_data["members"]:
            team_data["members"].append(ctx.author.id)
        
        save_team_data({"teams": TEAMS, "current_matches": CURRENT_MATCHES})
        
        embed = discord.Embed(
            description=f"✅ {ctx.author.mention} が **{team_name}** に参加しました！",
            color=team_data["color"]
        )
        await ctx.send(embed=embed)
        
    except discord.Forbidden:
        await ctx.send("❌ Botにロール管理権限がありません")

@bot.command(name="setmatch")
async def setmatch_cmd(ctx, team1: str, team2: str, round_name: str = None):
    """対戦を設定（ラウンド名をオプションで指定可能）"""
    if team1 not in TEAMS or team2 not in TEAMS:
        await ctx.send("❌ チームが存在しません")
        return
    
    # 運営チャンネルかどうかをチェック
    is_admin_channel = ctx.channel.id == SETTINGS["admin_channel_id"]
    
    # 対戦情報を設定
    target_channel = ctx.channel
    match_channel_created = False
    
    # 運営チャンネルで実行された場合は自動で対戦チャンネルを作成
    if is_admin_channel and SETTINGS["auto_create_channels"]:
        match_channel = await channel_manager.create_match_channels(ctx.guild, team1, team2, round_name)
        if match_channel:
            target_channel = match_channel
            match_channel_created = True
        else:
            await ctx.send("❌ 対戦チャンネルの作成に失敗しました。手動で設定を続行します。")
    
    # 対象チャンネルの対戦情報を設定
    CURRENT_MATCHES[target_channel.id] = {
        "team1": team1,
        "team2": team2,
        "set_by": ctx.author.name,
        "set_at": datetime.now().isoformat(),
        "admin_channel": ctx.channel.id if is_admin_channel else None,
        "match_channel": target_channel.id if match_channel_created else None,
        "round_name": round_name
    }
    save_team_data({"teams": TEAMS, "current_matches": CURRENT_MATCHES})
    
    team1_data = TEAMS[team1]
    team2_data = TEAMS[team2]
    team1_role = ctx.guild.get_role(team1_data["role_id"])
    team2_role = ctx.guild.get_role(team2_data["role_id"])
    
    # 埋め込みメッセージを作成
    title = "🎯 対戦設定完了"
    if round_name:
        title = f"🎯 {round_name} 対戦設定完了"
    
    embed = discord.Embed(
        title=title,
        description=f"**{team1}** 🆚 **{team2}**",
        color=0x00ff00
    )
    
    embed.add_field(name="チーム1", value=team1_role.mention if team1_role else team1, inline=True)
    embed.add_field(name="チーム2", value=team2_role.mention if team2_role else team2, inline=True)
    embed.add_field(name="設定者", value=ctx.author.mention, inline=True)
    
    if round_name:
        embed.add_field(name="ラウンド", value=round_name, inline=True)
    
    if match_channel_created:
        embed.add_field(name="対戦チャンネル", value=target_channel.mention, inline=True)
        embed.add_field(name="MapBan開始", value=f"{target_channel.mention} で `!mapban start`", inline=False)
        
        # 運営チャンネルにアナウンスを送信
        await channel_manager.send_match_announcement(ctx.channel, target_channel, team1, team2, round_name)
    else:
        embed.add_field(name="MapBan開始", value="`!mapban start`", inline=False)
        embed.add_field(name="チャンネル", value=ctx.channel.mention, inline=True)
    
    await ctx.send(embed=embed)

@bot.command(name="currentmatch")
async def currentmatch_cmd(ctx):
    """現在の対戦情報を表示"""
    channel_match = CURRENT_MATCHES.get(ctx.channel.id)
    
    if not channel_match:
        await ctx.send("❌ このチャンネルでは対戦が設定されていません")
        return
    
    team1 = channel_match["team1"]
    team2 = channel_match["team2"]
    team1_data = TEAMS[team1]
    team2_data = TEAMS[team2]
    team1_role = ctx.guild.get_role(team1_data["role_id"])
    team2_role = ctx.guild.get_role(team2_data["role_id"])
    round_name = channel_match.get("round_name")
    
    embed = discord.Embed(
        title="🎯 現在の対戦情報",
        description=f"**{team1}** 🆚 **{team2}**",
        color=0x3498db
    )
    
    embed.add_field(name="チーム1", value=team1_role.mention if team1_role else team1, inline=True)
    embed.add_field(name="チーム2", value=team2_role.mention if team2_role else team2, inline=True)
    embed.add_field(name="設定者", value=channel_match["set_by"], inline=True)
    embed.add_field(name="チャンネル", value=ctx.channel.mention, inline=True)
    
    if round_name:
        embed.add_field(name="ラウンド", value=round_name, inline=True)
    
    if ctx.channel.id in sessions:
        embed.add_field(name="ステータス", value="🟢 MapBan進行中", inline=True)
    else:
        embed.add_field(name="ステータス", value="⚪ 待機中", inline=True)
    
    await ctx.send(embed=embed)

@bot.command(name="teaminfo")
async def teaminfo_cmd(ctx, team_name: str = None):
    """チーム情報を表示"""
    if team_name:
        if team_name not in TEAMS:
            await ctx.send("❌ チームが見つかりません")
            return
        
        team_data = TEAMS[team_name]
        team_role = ctx.guild.get_role(team_data["role_id"])
        
        members = []
        for member_id in team_data["members"]:
            member = ctx.guild.get_member(member_id)
            if member:
                members.append(member.mention)
        
        embed = discord.Embed(
            title=f"🏆 {team_name}",
            color=team_data["color"]
        )
        embed.add_field(name="ロール", value=team_role.mention if team_role else "なし", inline=True)
        embed.add_field(name="人数", value=str(len(team_data["members"])), inline=True)
        embed.add_field(name="メンバー", value=", ".join(members) if members else "メンバーなし", inline=False)
        await ctx.send(embed=embed)
    else:
        if not TEAMS:
            await ctx.send("❌ 登録されているチームがありません")
            return
        
        embed = discord.Embed(title="📊 チーム一覧", color=0x3498db)
        for name, data in TEAMS.items():
            team_role = ctx.guild.get_role(data["role_id"])
            embed.add_field(
                name=f"🎯 {name}",
                value=f"メンバー: {len(data['members'])}人\nロール: {team_role.mention if team_role else 'なし'}",
                inline=False
            )
        await ctx.send(embed=embed)

@bot.command(name="mapban")
async def cmd_mapban(ctx, sub=None):
    """MapBanを開始"""
    if sub!="start":
        await ctx.send("使い方: `!mapban start`")
        return
        
    if not is_license_valid():
        await ctx.send("❌ ライセンスが無効です。`!activate ライセンスキー` でアクティベートしてください。")
        return
        
    channel_match = CURRENT_MATCHES.get(ctx.channel.id)
    if not channel_match:
        await ctx.send("❌ このチャンネルで先に対戦を設定してください (`!setmatch チーム1 チーム2`)")
        return
        
    if ctx.channel.id in sessions:
        await ctx.send("❌ このチャンネルでは既にMapBanが進行中です")
        return
        
    team1 = channel_match["team1"]
    team2 = channel_match["team2"]
    round_name = channel_match.get("round_name")
    
    sess = MapBanSession(ctx.channel, team1, team2, round_name)
    sessions[ctx.channel.id] = sess
    
    team1_data = TEAMS[team1]
    team2_data = TEAMS[team2]
    
    title = "🎯 MapBan 開始"
    if round_name:
        title = f"🎯 {round_name} MapBan 開始"
    
    embed = discord.Embed(
        title=title,
        description=f"**{team1}** 🆚 **{team2}**",
        color=team1_data["color"]
    )
    embed.add_field(name="チャンネル", value=ctx.channel.mention, inline=True)
    await ctx.send(embed=embed)
    
    step = sess.current_step()
    await ctx.send(f"🎯 **{sess.actor_name(step['actor'])}** のターン — BANしてください", view=MapButtonsView(sess, "ban"))

@bot.command(name="result")
async def result_cmd(ctx, winner: str, score: str):
    """試合結果を登録"""
    if not is_license_valid():
        await ctx.send("❌ ライセンスが無効です。`!activate ライセンスキー` でアクティベートしてください。")
        return
    
    channel_match = CURRENT_MATCHES.get(ctx.channel.id)
    if not channel_match:
        await ctx.send("❌ このチャンネルでは対戦が設定されていません")
        return
    
    session = sessions.get(ctx.channel.id)
    if not session:
        await ctx.send("❌ このチャンネルではMapBanが開始されていません")
        return
    
    await record_match_result(ctx, session, winner, score)

@bot.command(name="results")
async def results_cmd(ctx, round_name: str = None):
    """試合結果一覧を表示（ラウンド指定可能、全チャンネル対象）"""
    data = load_match_data()
    matches = data.get("matches", [])
    
    if not matches:
        await ctx.send("❌ 登録された試合結果がありません")
        return
    
    if round_name:
        # 特定のラウンドの試合をフィルタリング
        filtered_matches = [m for m in matches if m.get("round_name") == round_name]
        if not filtered_matches:
            await ctx.send(f"❌ {round_name} の試合結果がありません")
            return
        display_matches = filtered_matches[-10:]  # 最新10試合を表示
        title = f"📊 {round_name} の試合結果（全チャンネル）"
        total_count = len(filtered_matches)
    else:
        # 全試合を表示（最新15試合）
        display_matches = matches[-15:]
        title = "📊 全試合結果（最新）"
        total_count = len(matches)
    
    embed = discord.Embed(title=title, color=0x3498db)
    
    for match in display_matches:
        # 基本情報
        result_text = f"**🏆 {match['winner']}** の勝利\n**📊 スコア: {match['score']}**\n⏰ {match['date']}"
        
        # チャンネル情報を追加
        channel_info = f"💬 {match['channel']}"
        result_text += f"\n{channel_info}"
        
        # ラウンド情報がある場合は表示
        if match.get("round_name"):
            result_text += f"\n🏅 **ラウンド:** {match['round_name']}"
        
        # DECIDERマップのみ表示
        if match.get("mapban_result") and match["mapban_result"]["decider_maps"]:
            decider_maps = match["mapban_result"]["decider_maps"]
            result_text += f"\n🎯 **DECIDER:** {', '.join(decider_maps)}"
        
        embed.add_field(
            name=f"🆚 {match['team1']} vs {match['team2']}",
            value=result_text,
            inline=False
        )
    
    display_count = len(display_matches)
    embed.set_footer(text=f"全 {total_count} 試合中 最新{display_count}試合を表示")
    
    await ctx.send(embed=embed)

@bot.command(name="rounds")
async def rounds_cmd(ctx):
    """登録されているラウンド一覧を表示（試合数と勝率も表示）"""
    data = load_match_data()
    matches = data.get("matches", [])
    
    if not matches:
        await ctx.send("❌ 登録された試合結果がありません")
        return
    
    # ラウンド名を収集
    rounds_data = {}
    for match in matches:
        round_name = match.get("round_name")
        if round_name:
            if round_name not in rounds_data:
                rounds_data[round_name] = {
                    "matches": [],
                    "teams": {}
                }
            rounds_data[round_name]["matches"].append(match)
            
            # チームごとの勝敗を集計
            winner = match["winner"]
            if winner not in rounds_data[round_name]["teams"]:
                rounds_data[round_name]["teams"][winner] = {"wins": 0, "total": 0}
            rounds_data[round_name]["teams"][winner]["wins"] += 1
            
            # 両チームの試合数をカウント
            for team in [match["team1"], match["team2"]]:
                if team not in rounds_data[round_name]["teams"]:
                    rounds_data[round_name]["teams"][team] = {"wins": 0, "total": 0}
                rounds_data[round_name]["teams"][team]["total"] += 1
    
    if not rounds_data:
        await ctx.send("❌ ラウンド情報が登録された試合がありません")
        return
    
    embed = discord.Embed(title="🏅 ラウンド一覧と統計", color=0x9b59b6)
    
    for round_name, data in sorted(rounds_data.items()):
        matches_count = len(data["matches"])
        
        # 最多勝利チームを計算
        top_teams = []
        for team, stats in data["teams"].items():
            if stats["total"] > 0:
                win_rate = (stats["wins"] / stats["total"]) * 100
                top_teams.append((team, stats["wins"], stats["total"], win_rate))
        
        # 勝率でソート
        top_teams.sort(key=lambda x: (x[1], x[3]), reverse=True)
        
        # 統計情報を作成
        stats_text = f"試合数: {matches_count}試合\n"
        
        if top_teams:
            top_team, wins, total, win_rate = top_teams[0]
            stats_text += f"最多勝利: {top_team} ({wins}勝)\n"
            if total >= 3:  # ある程度試合数がある場合のみ勝率を表示
                stats_text += f"勝率: {win_rate:.1f}%"
        
        stats_text += f"\n`!results {round_name}` で詳細を表示"
        
        embed.add_field(
            name=f"🎯 {round_name}",
            value=stats_text,
            inline=True
        )
    
    # 全体の統計も追加
    total_matches = len(matches)
    unique_teams = set()
    for match in matches:
        unique_teams.add(match["team1"])
        unique_teams.add(match["team2"])
    
    embed.add_field(
        name="📊 全体統計",
        value=f"総試合数: {total_matches}試合\n参加チーム数: {len(unique_teams)}チーム\nラウンド数: {len(rounds_data)}種類",
        inline=False
    )
    
    await ctx.send(embed=embed)

@bot.command(name="team_results")
async def team_results_cmd(ctx, team_name: str = None):
    """チーム別の戦績を表示"""
    data = load_match_data()
    matches = data.get("matches", [])
    
    if not matches:
        await ctx.send("❌ 登録された試合結果がありません")
        return
    
    if team_name:
        # 特定チームの試合をフィルタリング
        if team_name not in TEAMS:
            await ctx.send("❌ 指定されたチームは存在しません")
            return
        
        team_matches = []
        for match in matches:
            if match["team1"] == team_name or match["team2"] == team_name:
                team_matches.append(match)
        
        if not team_matches:
            await ctx.send(f"❌ {team_name} の試合結果がありません")
            return
        
        # 戦績を計算
        wins = 0
        losses = 0
        recent_matches = team_matches[-10:]  # 最新10試合
        
        for match in team_matches:
            if match["winner"] == team_name:
                wins += 1
            else:
                losses += 1
        
        total = wins + losses
        win_rate = (wins / total * 100) if total > 0 else 0
        
        embed = discord.Embed(
            title=f"🏆 {team_name} の戦績",
            color=TEAMS[team_name].get("color", 0x3498db)
        )
        
        embed.add_field(name="勝利", value=f"{wins}勝", inline=True)
        embed.add_field(name="敗北", value=f"{losses}敗", inline=True)
        embed.add_field(name="勝率", value=f"{win_rate:.1f}%", inline=True)
        embed.add_field(name="総試合数", value=f"{total}試合", inline=True)
        
        # 最近の試合結果
        recent_text = ""
        for match in recent_matches:
            opponent = match["team2"] if match["team1"] == team_name else match["team1"]
            result = "✅" if match["winner"] == team_name else "❌"
            score = match["score"]
            round_info = f" ({match['round_name']})" if match.get('round_name') else ""
            recent_text += f"{result} vs {opponent} {score}{round_info}\n"
        
        if recent_text:
            embed.add_field(
                name="📈 最近の試合（最新10試合）",
                value=recent_text,
                inline=False
            )
        
        await ctx.send(embed=embed)
        
    else:
        # 全チームの勝率ランキングを表示
        team_stats = {}
        
        for match in matches:
            for team in [match["team1"], match["team2"]]:
                if team not in team_stats:
                    team_stats[team] = {"wins": 0, "total": 0}
                team_stats[team]["total"] += 1
                if match["winner"] == team:
                    team_stats[team]["wins"] += 1
        
        # 勝率でソート（最低3試合以上）
        ranked_teams = []
        for team, stats in team_stats.items():
            if stats["total"] >= 3:  # 最低3試合以上
                win_rate = (stats["wins"] / stats["total"]) * 100
                ranked_teams.append((team, stats["wins"], stats["total"], win_rate))
        
        ranked_teams.sort(key=lambda x: (x[3], x[1]), reverse=True)
        
        embed = discord.Embed(title="🏅 チーム勝率ランキング", color=0xffd700)
        
        if not ranked_teams:
            embed.add_field(
                name="情報",
                value="十分な試合数があるチームがありません（各チーム最低3試合以上必要）",
                inline=False
            )
        else:
            for i, (team, wins, total, win_rate) in enumerate(ranked_teams[:10]):  # トップ10
                medal = "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else f"{i+1}."
                embed.add_field(
                    name=f"{medal} {team}",
                    value=f"{win_rate:.1f}% ({wins}勝{total-wins}敗)",
                    inline=True
                )
        
        await ctx.send(embed=embed)

@bot.command(name="status")
async def status_cmd(ctx):
    """サーバーステータスを表示"""
    active_sessions = len(sessions)
    total_teams = len(TEAMS)
    total_matches = len(load_match_data().get("matches", []))
    
    embed = discord.Embed(title="📊 サーバーステータス", color=0x9b59b6)
    embed.add_field(name="進行中MapBan", value=f"{active_sessions}チャンネル", inline=True)
    embed.add_field(name="登録チーム数", value=f"{total_teams}チーム", inline=True)
    embed.add_field(name="総試合数", value=f"{total_matches}試合", inline=True)
    
    if sessions:
        active_list = []
        for channel_id, session in sessions.items():
            channel = bot.get_channel(channel_id)
            if channel:
                status = "✅ 完了" if session.completed else "🟡 進行中"
                round_info = f" ({session.round_name})" if session.round_name else ""
                active_list.append(f"{channel.mention} - {session.team1} vs {session.team2}{round_info} ({status})")
        
        embed.add_field(
            name="📋 アクティブセッション",
            value="\n".join(active_list) if active_list else "なし",
            inline=False
        )
    
    await ctx.send(embed=embed)

@bot.command(name="cleanup")
async def cleanup_cmd(ctx):
    """進行中のセッションを強制終了"""
    if ctx.channel.id in sessions:
        del sessions[ctx.channel.id]
        await ctx.send("✅ セッションをクリーンアップしました")
    else:
        await ctx.send("❌ このチャンネルには進行中のセッションがありません")

# ===== 運営コマンド =====
@bot.command(name="setup")
@commands.has_permissions(administrator=True)
async def setup_cmd(ctx, admin_channel: discord.TextChannel = None):
    """Botの基本設定"""
    if admin_channel:
        SETTINGS["admin_channel_id"] = admin_channel.id
        await ctx.send(f"✅ 運営チャンネルを {admin_channel.mention} に設定しました")
    else:
        SETTINGS["admin_channel_id"] = ctx.channel.id
        await ctx.send(f"✅ 運営チャンネルをこのチャンネルに設定しました")
    
    embed = discord.Embed(title="⚙️ Bot設定", color=0x9b59b6)
    embed.add_field(name="運営チャンネル", value=f"<#{SETTINGS['admin_channel_id']}>", inline=True)
    embed.add_field(name="自動チャンネル作成", value="有効" if SETTINGS["auto_create_channels"] else "無効", inline=True)
    embed.add_field(name="カテゴリ名", value=SETTINGS["category_name"], inline=True)
    
    await ctx.send(embed=embed)

@bot.command(name="toggle_auto_channel")
@commands.has_permissions(administrator=True)
async def toggle_auto_channel_cmd(ctx):
    """自動チャンネル作成の有効/無効を切り替え"""
    SETTINGS["auto_create_channels"] = not SETTINGS["auto_create_channels"]
    status = "有効" if SETTINGS["auto_create_channels"] else "無効"
    await ctx.send(f"✅ 自動チャンネル作成を **{status}** に設定しました")

@bot.command(name="admin_status")
@commands.has_permissions(administrator=True)
async def admin_status_cmd(ctx):
    """運営用ステータス表示"""
    if not SETTINGS["admin_channel_id"]:
        await ctx.send("❌ 先に `!setup` コマンドで運営チャンネルを設定してください")
        return
    
    active_sessions = len(sessions)
    total_teams = len(TEAMS)
    total_matches = len(load_match_data().get("matches", []))
    
    embed = discord.Embed(title="👑 運営用ステータス", color=0xe67e22)
    embed.add_field(name="進行中MapBan", value=f"{active_sessions}チャンネル", inline=True)
    embed.add_field(name="登録チーム数", value=f"{total_teams}チーム", inline=True)
    embed.add_field(name="総試合数", value=f"{total_matches}試合", inline=True)
    embed.add_field(name="運営チャンネル", value=f"<#{SETTINGS['admin_channel_id']}>", inline=True)
    embed.add_field(name="自動チャンネル作成", value="有効" if SETTINGS["auto_create_channels"] else "無効", inline=True)
    
    # アクティブな対戦一覧
    if CURRENT_MATCHES:
        match_list = []
        for channel_id, match in CURRENT_MATCHES.items():
            channel = bot.get_channel(channel_id)
            if channel:
                status = "🟢 進行中" if channel_id in sessions else "⚪ 待機中"
                round_info = f" ({match['round_name']})" if match.get('round_name') else ""
                match_list.append(f"{channel.mention} - {match['team1']} vs {match['team2']}{round_info} ({status})")
        
        embed.add_field(
            name="📋 アクティブな対戦",
            value="\n".join(match_list) if match_list else "なし",
            inline=False
        )
    
    await ctx.send(embed=embed)

@bot.command(name="cleanup_channels")
@commands.has_permissions(administrator=True)
async def cleanup_channels_cmd(ctx):
    """使用されていない対戦チャンネルを整理"""
    category = None
    for cat in ctx.guild.categories:
        if cat.name == SETTINGS["category_name"]:
            category = cat
            break
    
    if not category:
        await ctx.send("❌ 対戦カテゴリが見つかりません")
        return
    
    deleted_count = 0
    for channel in category.channels:
        # 最後のメッセージをチェック
        try:
            messages = [message async for message in channel.history(limit=1)]
            if messages:
                last_message = messages[0]
                # 48時間以上経過しているかつMapBan完了しているチャンネルを削除
                if (datetime.now() - last_message.created_at).days > 2:
                    await channel.delete()
                    deleted_count += 1
        except:
            continue
    
    await ctx.send(f"✅ {deleted_count}個の古いチャンネルを削除しました")

@bot.command(name="test_notification")
@commands.has_permissions(administrator=True)
async def test_notification_cmd(ctx):
    """通知機能のテスト"""
    if not SETTINGS["admin_channel_id"]:
        await ctx.send("❌ 先に `!setup` コマンドで運営チャンネルを設定してください")
        return
    
    test_match_data = {
        "team1": "テストチームA",
        "team2": "テストチームB", 
        "winner": "テストチームA",
        "score": "7-5",
        "date": datetime.now().strftime("%Y/%m/%d %H:%M"),
        "recorded_by": ctx.author.name,
        "channel": ctx.channel.name,
        "mapban_result": {
            "decider_maps": ["カフェ", "銀行"]
        },
        "round_name": "テストラウンド"
    }
    
    await send_result_notification(test_match_data)
    await ctx.send("✅ テスト通知を送信しました")

@bot.command(name="recent_results")
@commands.has_permissions(administrator=True)
async def recent_results_cmd(ctx, count: int = 5):
    """運営用：最近の試合結果を表示"""
    data = load_match_data()
    matches = data.get("matches", [])
    
    if not matches:
        await ctx.send("❌ 登録された試合結果がありません")
        return
    
    recent_matches = matches[-count:]
    
    embed = discord.Embed(title="📊 最近の試合結果（運営用）", color=0x9b59b6)
    
    for match in recent_matches:
        result_text = (
            f"**🏆 {match['winner']}** の勝利\n"
            f"**📊 {match['score']}**\n"
            f"⏰ {match['date']}\n"
            f"💬 {match['channel']}\n"
            f"📝 {match['recorded_by']}"
        )
        
        if match.get("round_name"):
            result_text += f"\n🏅 **ラウンド:** {match['round_name']}"
        
        if match.get("mapban_result") and match["mapban_result"]["decider_maps"]:
            decider_maps = match["mapban_result"]["decider_maps"]
            result_text += f"\n🎯 **DECIDER:** {', '.join(decider_maps)}"
        
        embed.add_field(
            name=f"🆚 {match['team1']} vs {match['team2']}",
            value=result_text,
            inline=False
        )
    
    embed.set_footer(text=f"最新{len(recent_matches)}試合を表示")
    await ctx.send(embed=embed)

@bot.command(name="dice")
async def dice_cmd(ctx):
    """ダイスを振る"""
    r = random.randint(1,100)
    await ctx.send(f"🎲 ダイス → **{r}**")

@bot.command(name="map_stats")
async def map_stats_cmd(ctx):
    """マップ統計を表示（BAN率とPICK率）"""
    data = load_match_data()
    matches = data.get("matches", [])
    
    if not matches:
        await ctx.send("❌ 登録された試合結果がありません")
        return
    
    # MapBan結果がある試合のみフィルタリング
    mapban_matches = [m for m in matches if m.get("mapban_result")]
    
    if not mapban_matches:
        await ctx.send("❌ MapBan結果が登録された試合がありません")
        return
    
    # マップ別統計
    map_stats = {}
    total_matches = len(mapban_matches)
    
    for match in mapban_matches:
        mapban_result = match.get("mapban_result", {})
        banned_maps = mapban_result.get("banned", [])
        decider_maps = mapban_result.get("decider_maps", [])
        
        # 全マップを初期化
        for map_name in MAPS:
            if map_name not in map_stats:
                map_stats[map_name] = {
                    "bans": 0,
                    "picks": 0,
                    "total_appearances": 0
                }
            map_stats[map_name]["total_appearances"] += 1
        
        # BANされたマップ
        for map_name in banned_maps:
            if map_name in map_stats:
                map_stats[map_name]["bans"] += 1
        
        # PICKされたマップ（DECIDER）
        for map_name in decider_maps:
            if map_name in map_stats:
                map_stats[map_name]["picks"] += 1
    
    # 統計計算
    map_rankings = []
    for map_name, stats in map_stats.items():
        total = stats["total_appearances"]
        ban_rate = (stats["bans"] / total * 100) if total > 0 else 0
        pick_rate = (stats["picks"] / total * 100) if total > 0 else 0
        play_rate = pick_rate  # プレイ率 = PICK率
        
        map_rankings.append({
            "map": map_name,
            "bans": stats["bans"],
            "picks": stats["picks"],
            "ban_rate": round(ban_rate, 1),
            "pick_rate": round(pick_rate, 1),
            "play_rate": round(play_rate, 1)
        })
    
    # プレイ率でソート
    map_rankings.sort(key=lambda x: x["play_rate"], reverse=True)
    
    # 埋め込みを作成
    embed = discord.Embed(
        title="🎯 マップ統計ランキング",
        description=f"全{total_matches}試合のMapBanデータを分析",
        color=0x9b59b6
    )
    
    # プレイ率ランキング（TOP10）
    play_rank_text = ""
    for i, ranking in enumerate(map_rankings[:10]):
        medal = "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else f"{i+1}."
        play_rank_text += f"{medal} **{ranking['map']}** - {ranking['play_rate']}%\n"
    
    embed.add_field(
        name="🏆 プレイ率ランキング（DECIDER選出率）",
        value=play_rank_text or "データなし",
        inline=False
    )
    
    # BAN率ランキング（TOP5）
    ban_rankings = sorted(map_rankings, key=lambda x: x["ban_rate"], reverse=True)
    ban_rank_text = ""
    for i, ranking in enumerate(ban_rankings[:5]):
        ban_rank_text += f"**{ranking['map']}** - {ranking['ban_rate']}%\n"
    
    embed.add_field(
        name="🚫 BAN率ランキング",
        value=ban_rank_text or "データなし",
        inline=True
    )
    
    # 最も選ばれるマップ（PICK率TOP3）
    pick_rankings = sorted(map_rankings, key=lambda x: x["pick_rate"], reverse=True)
    pick_rank_text = ""
    for i, ranking in enumerate(pick_rankings[:3]):
        pick_rank_text += f"**{ranking['map']}** - {ranking['pick_rate']}%\n"
    
    embed.add_field(
        name="⭐ PICK率ランキング",
        value=pick_rank_text or "データなし",
        inline=True
    )
    
    # 統計サマリー
    total_bans = sum(stats["bans"] for stats in map_stats.values())
    total_picks = sum(stats["picks"] for stats in map_stats.values())
    
    embed.add_field(
        name="📊 統計サマリー",
        value=(
            f"総試合数: {total_matches}試合\n"
            f"総BAN数: {total_bans}回\n"
            f"総PICK数: {total_picks}回\n"
            f"分析対象マップ: {len(MAPS)}種類"
        ),
        inline=False
    )
    
    await ctx.send(embed=embed)

@bot.command(name="map_detail")
async def map_detail_cmd(ctx, map_name: str = None):
    """特定マップの詳細統計を表示"""
    data = load_match_data()
    matches = data.get("matches", [])
    
    if not matches:
        await ctx.send("❌ 登録された試合結果がありません")
        return
    
    # MapBan結果がある試合のみフィルタリング
    mapban_matches = [m for m in matches if m.get("mapban_result")]
    
    if not mapban_matches:
        await ctx.send("❌ MapBan結果が登録された試合がありません")
        return
    
    if not map_name:
        # マップ一覧を表示
        embed = discord.Embed(
            title="🗺️ 分析対象マップ一覧",
            description="以下のマップの詳細統計を表示できます",
            color=0x3498db
        )
        
        maps_text = ""
        for i, map_name in enumerate(MAPS, 1):
            maps_text += f"{i}. {map_name}\n"
        
        embed.add_field(
            name="マップリスト",
            value=maps_text,
            inline=False
        )
        
        embed.add_field(
            name="使い方",
            value="`!map_detail マップ名` で詳細を表示\n例: `!map_detail カフェ`",
            inline=False
        )
        
        await ctx.send(embed=embed)
        return
    
    if map_name not in MAPS:
        await ctx.send(f"❌ '{map_name}' は登録されていないマップです")
        return
    
    # 特定マップの統計を計算
    total_matches = len(mapban_matches)
    bans = 0
    picks = 0
    recent_matches = []
    
    for match in mapban_matches[-10:]:  # 最近の10試合
        mapban_result = match.get("mapban_result", {})
        banned_maps = mapban_result.get("banned", [])
        decider_maps = mapban_result.get("decider_maps", [])
        
        if map_name in banned_maps:
            bans += 1
            recent_matches.append(f"❌ BAN - {match['team1']} vs {match['team2']}")
        elif map_name in decider_maps:
            picks += 1
            recent_matches.append(f"✅ PICK - {match['team1']} vs {match['team2']}")
    
    total_appearances = bans + picks
    ban_rate = (bans / total_matches * 100) if total_matches > 0 else 0
    pick_rate = (picks / total_matches * 100) if total_matches > 0 else 0
    play_rate = pick_rate
    
    # 埋め込みを作成
    embed = discord.Embed(
        title=f"🗺️ {map_name} の詳細統計",
        color=0xe67e22
    )
    
    # 基本統計
    embed.add_field(
        name="📊 基本統計",
        value=(
            f"出現試合数: {total_appearances}試合\n"
            f"BANされた回数: {bans}回\n"
            f"PICKされた回数: {picks}回\n"
            f"分析対象試合数: {total_matches}試合"
        ),
        inline=False
    )
    
    # 確率統計
    embed.add_field(
        name="📈 確率統計",
        value=(
            f"BAN率: {ban_rate:.1f}%\n"
            f"PICK率: {pick_rate:.1f}%\n"
            f"プレイ率: {play_rate:.1f}%"
        ),
        inline=True
    )
    
    # 最近の出現状況
    recent_text = "\n".join(recent_matches[-5:]) if recent_matches else "最近の出現はありません"
    embed.add_field(
        name="🕒 最近の出現状況（最新5試合）",
        value=recent_text,
        inline=False
    )
    
    # 評価コメント
    if play_rate >= 20:
        comment = "⭐ 人気マップ - 頻繁にプレイされています"
    elif play_rate >= 10:
        comment = "👍 安定マップ - ほどほどにプレイされています"
    elif play_rate > 0:
        comment = "💤 レアマップ - たまにプレイされます"
    else:
        comment = "🚫 未プレイ - まだ一度もプレイされていません"
    
    embed.add_field(
        name="💬 評価",
        value=comment,
        inline=False
    )
    
    await ctx.send(embed=embed)

@bot.command(name="help")
async def help_cmd(ctx):
    """ヘルプを表示"""
    embed = discord.Embed(title="🎯 Tournament Tool ヘルプ", color=0x3498db)
    
    embed.add_field(
        name="🔑 ライセンス",
        value="`!activate キー` - ライセンス有効化\n`!license` - ライセンス情報表示",
        inline=False
    )
    
    embed.add_field(
        name="🏆 チーム管理", 
        value="`!createteam 名前 色` - チーム作成\n`!join チーム名` - チーム参加\n`!teaminfo [チーム名]` - チーム情報",
        inline=False
    )
    
    embed.add_field(
        name="🎯 試合管理",
        value="`!setmatch チーム1 チーム2 [ラウンド名]` - 対戦設定（ラウンド指定可）\n`!currentmatch` - 現在の対戦表示\n`!mapban start` - MapBan開始\n`!result 勝者 スコア` - 結果登録\n`!results [ラウンド名]` - 結果一覧\n`!rounds` - ラウンド一覧表示\n`!team_results [チーム名]` - チーム戦績",
        inline=False
    )
    
    embed.add_field(
        name="🗺️ マップ統計",
        value="`!map_stats` - マップ統計ランキング\n`!map_detail [マップ名]` - マップ詳細統計",
        inline=False
    )
    
    embed.add_field(
        name="👑 運営コマンド",
        value="`!setup [チャンネル]` - Bot設定\n`!admin_status` - 運営用ステータス\n`!toggle_auto_channel` - 自動チャンネル切り替え\n`!cleanup_channels` - チャンネル整理\n`!test_notification` - 通知テスト\n`!recent_results [数]` - 最近の結果",
        inline=False
    )
    
    embed.add_field(
        name="📊 システム",
        value="`!status` - サーバーステータス\n`!cleanup` - セッション強制終了\n`!dice` - ダイスロール\n`!help` - このヘルプ",
        inline=False
    )
    
    embed.add_field(
        name="💡 ラウンド機能",
        value="• `!setmatch チームA チームB 1回戦` - ラウンド指定で対戦設定\n• `!results 1回戦` - 特定ラウンドの結果表示\n• `!rounds` - 全ラウンド一覧表示\n• `!team_results` - チーム勝率ランキング",
        inline=False
    )
    
    await ctx.send(embed=embed)

@bot.event
async def on_ready():
    global channel_manager
    channel_manager = ChannelManager(bot)
    
    print("🎯 FCN Tournament Tool v0.1 起動完了")
    license_data = load_license()
    if license_data.get("activated"):
        expires = datetime.fromisoformat(license_data["expires"])
        remaining = (expires - datetime.now()).days
        print(f"✅ ライセンス有効 - 残り{remaining}日")
    else:
        print("❌ ライセンス未アクティベート")
    
    print(f"📊 登録チーム数: {len(TEAMS)}")
    print(f"🎮 アクティブセッション数: {len(sessions)}")
    print(f"💾 データファイル: {LICENSE_FILE}, {MATCH_DATA_FILE}, {TEAM_DATA_FILE}")

# ===== ボット実行 =====
if __name__ == "__main__":
    token = CONFIG.get("discord_token")
    if token:
        print("🎯 Botを起動します...")
        bot.run(token)
    else:
        print("❌ トークンが見つかりません。config.jsonファイルを確認してください。")
        print("📝 config.jsonの例:")
        print("""
{
    "discord_token": "あなたのDiscordボットトークン",
    "admin_channel_id": null,
    "category_name": "🎯 対戦マッチ", 
    "text_channel_prefix": "🆚match-",
    "auto_create_channels": true
}
""")