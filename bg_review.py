import argparse
import concurrent.futures
import datetime
import glob
import gzip
import html
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser


# HearthstoneJSON カードマスタ・カード画像のローカルキャッシュ設定
CATALOG_CACHE_VERSION = 2
CATALOG_CACHE_TTL_SECONDS = 24 * 60 * 60
IMAGE_MISSING_CACHE_TTL_SECONDS = 24 * 60 * 60
IMAGE_DOWNLOAD_MAX_WORKERS = 12
IMAGE_DOWNLOAD_TIMEOUT = 10
HTML_LOCAL_IMAGE_DIRNAME = "img_cache"

# バトルグラウンド種族定義（現行プール10種族 + ナーガ復帰時用ラベル）
BG_BASE_TRIBES = [
    "ABERRATION",
    "UNDEAD",
    "ELEMENTALS",
    "QUILLBOAR",
    "DRAGON",
    "MURLOC",
    "MECH",
    "DEMON",
    "PIRATE",
    "BEAST",
]
SUPPORTED_LANGS = ("ja", "en")
LANG_LOCALE_MAP = {
    "ja": "jaJP",
    "en": "enUS",
}

BG_TRIBE_LABELS_BY_LANG = {
    "ja": {
        "ABERRATION": "異形",
        "UNDEAD": "アンデッド",
        "ELEMENTALS": "エレメンタル",
        "QUILLBOAR": "キルボア",
        "DRAGON": "ドラゴン",
        "MURLOC": "マーロック",
        "MECH": "メカ",
        "DEMON": "悪魔",
        "PIRATE": "海賊",
        "BEAST": "獣",
        "NAGA": "ナーガ",
    },
    "en": {
        "ABERRATION": "Aberration",
        "UNDEAD": "Undead",
        "ELEMENTALS": "Elemental",
        "QUILLBOAR": "Quilboar",
        "DRAGON": "Dragon",
        "MURLOC": "Murloc",
        "MECH": "Mech",
        "DEMON": "Demon",
        "PIRATE": "Pirate",
        "BEAST": "Beast",
        "NAGA": "Naga",
    },
}
BG_TRIBE_LABELS = BG_TRIBE_LABELS_BY_LANG["ja"]

# HearthstoneJSON cards.json の race / races 表記用ラベル
CARD_RACE_LABELS_BY_LANG = {
    "ja": {
        **BG_TRIBE_LABELS_BY_LANG["ja"],
        "ALL": "すべて",
        "ELEMENTAL": "エレメンタル",
        "MECHANICAL": "メカ",
        "QUILBOAR": "キルボア",
    },
    "en": {
        **BG_TRIBE_LABELS_BY_LANG["en"],
        "ALL": "All",
        "ELEMENTAL": "Elemental",
        "MECHANICAL": "Mech",
        "QUILBOAR": "Quilboar",
    },
}

SHOP_BUFF_TRIBE_BY_CARD_ID = {
    "BG_ShopBuff_Beast": "BEAST",
    "BG_ShopBuff_Demon": "DEMON",
    "BG_ShopBuff_Dragon": "DRAGON",
    "BG_ShopBuff_Elemental": "ELEMENTAL",
    "BG_ShopBuff_Mech": "MECH",
    "BG_ShopBuff_Murloc": "MURLOC",
    "BG_ShopBuff_Naga": "NAGA",
    "BG_ShopBuff_Pirate": "PIRATE",
    "BG_ShopBuff_Quilboar": "QUILLBOAR",
    "BG_ShopBuff_Undead": "UNDEAD",
}

DISCOVER_SOURCE_LABELS_BY_LANG = {
    "ja": {
        "TB_BaconShop_Triples_01": "トリプル報酬",
        "BG30_Trinket_1st": "下級装飾品",
        "BG30_Trinket_2nd": "上級装飾品",
    },
    "en": {
        "TB_BaconShop_Triples_01": "Triple Reward",
        "BG30_Trinket_1st": "Lesser Trinket",
        "BG30_Trinket_2nd": "Greater Trinket",
    },
}

I18N = {
    "ja": {
        "unknown": "不明",
        "none": "なし",
        "discover_default": "発見",
        "trinket_lesser": "下級",
        "trinket_greater": "上級",
        "tribe_sep": "・",
        "kw_golden": "ゴールデン",
        "kw_taunt": "挑発",
        "kw_ds": "聖盾",
        "kw_reborn": "蘇り",
        "kw_poison": "猛毒",
        "kw_venom": "毒袋",
        "kw_wf": "疾風",
        "kw_stealth": "隠れ身",
        "kw_resilient": "強靭",
        "gold_title": "所持金 {num}",
        "tier_cost_title": "ターン開始時の酒場グレードアップ必要コイン数",
        "tier_cost_label": "開始時UP費用",
        "tier_label": "酒場グレード",
        "tier_val": "開始 ★{start} → 終了 ★{end}",
        "place_prefix": "最終順位: ",
        "place_incomplete_suffix": "（途中終了）",
        "page_title_single": "バトルグラウンド振り返りログ（第{game_idx}試合）",
        "page_title_multi": "バトルグラウンド振り返りログ（リロール別）",
        "nav_aria": "試合ナビゲーション",
        "nav_label": "移動:",
        "nav_toc": "目次",
        "nav_place_prefix": "{place}・",
        "nav_game_pill": "第 {game_idx} 試合（{place_str}{turns}T）",
        "h1_title": "バトルグラウンド 振り返りレポート",
        "toc_title_single": "目次（第 {game_idx} 試合）",
        "toc_title_multi": "目次（全 {count} 試合）",
        "toc_dg_summary": " / 恵み {count}回",
        "toc_ban_summary": " / BAN: {names}",
        "game_heading": "第 {game_idx} 試合",
        "toc_game_meta": "全 {turns} ターン / 最大 ★{max_tier}{dg}{ban}",
        "toc_turn_title": "第{game_idx}試合 ターン{turn}（★{t_start}→★{t_end}）",
        "back_to_toc": "↑ 目次へ",
        "timing_before_reroll": "リロール前",
        "timing_after_reroll": "{n}回目リロール後",
        "gold_on_discover": "発見時",
        "dg_header": "✦ 悪夢の恵み（発見・{timing}）",
        "badge_chosen": "選択",
        "discover_header": "🔎 発見：{src}（{timing}）",
        "active_tribes_complete": "出現種族（{cnt}）",
        "active_tribes_partial": "確認できた種族（{cnt}/5）",
        "banned_tribes_complete": "BAN種族（{cnt}）",
        "banned_tribes_partial": "未出現 / BAN候補（{cnt}）",
        "tribe_note_complete": "※ Power.log にはBAN一覧が直接記録されないため、試合中に出現した単一種族ミニオンから推定しています",
        "tribe_note_partial": "※ 早期終了のため全5種族はログ未出現（出現した単一種族ミニオンから推定）",
        "tribe_section_title": "種族プール / BAN情報",
        "hero_choices_title": "試合開始時のヒーロー選択肢",
        "badge_reroll_from": "リロール前",
        "badge_locked": "ロック",
        "gold_start_label": "開始時",
        "reroll_meta": "リロール: {cnt}回",
        "life_header_title": "ターン開始時の残りライフ（体力+装甲）",
        "life_label": "自ライフ",
        "opp_preview_title": "このターンの対戦相手と酒場グレード推移",
        "turn_heading": "ターン {turn}",
        "roll_initial": "リロール前（初期提示）",
        "roll_nth": "{n}回目リロール後",
        "gold_at_roll": "ロール時",
        "gold_after_action": "行動後",
        "tavern_buff_label": "酒場バフ",
        "tavern_buff_tribe_label": "酒場バフ({tribe})",
        "tavern_spell_buff_label": "酒場呪文バフ",
        "tavern_buff_title": "このロール時点の酒場バフ",
        "tavern_spell_buff_title": "このロール時点の酒場の呪文バフ",
        "shop_lineup": "酒場のラインナップ",
        "badge_frozen": "凍結継続",
        "bought_in_roll": "このロールで購入",
        "badge_bought": "購入",
        "no_purchases": "購入なし",
        "gold_end_label": "残金",
        "hp_changed_badge": "変更",
        "hp_inline_label": "ヒロパ",
        "side_me": "自分",
        "side_opp": "相手",
        "fallback_me": "自分",
        "fallback_opp": "対戦相手",
        "ghost": "ゴースト",
        "chip_place": "順位 {place}",
        "chip_tier": "グレード ★{start} → ★{end}{up}",
        "chip_hp": "体力 {life}",
        "chip_triples": "トリプル {n}回",
        "my_board_label": "自分の盤面（{n}体）",
        "no_minions": "ミニオンなし",
        "my_hand_label": "自分の手札（{n}枚）",
        "no_hand": "手札なし",
        "lb_summary": "ロビー全員の状況（全{n}人：順位・開始/終了グレード・体力・トリプル・装飾品）",
        "lb_col_place": "順位",
        "lb_col_hero": "ヒーロー",
        "lb_col_tier": "酒場グレード",
        "lb_col_hp": "体力 / 装甲",
        "lb_col_triples": "トリプル",
        "lb_col_trinkets": "装飾品",
        "lb_tag_me": "自分",
        "lb_tag_opp": "対戦相手",
        "lb_triples_val": "{n}回",
        "combat_win": "勝利 (+{dmg})",
        "combat_loss": "敗北 (-{dmg})",
        "combat_tie": "引き分け",
        "combat_header": "⚔ 戦闘結果・対戦相手",
        "replay_btn": "▶ 戦闘を再現（{n}手）",
        "replay_btn_no_atk": "▶ 戦闘を再現",
        "replay_modal_aria": "戦闘リプレイ",
        "replay_prev_turn": "◀ 前のターン",
        "replay_next_turn": "次のターン ▶",
        "replay_turn_label": "ターン {turn}",
        "replay_game_turn_label": "第{game}試合 ターン {turn}",
        "replay_shortcuts": "Space: 再生/停止 ・ ←/→: コマ送り ・ R: 再再生 ・ Esc: 閉じる",
        "replay_phase_before": "攻撃前",
        "replay_phase_after": "攻撃後",
        "replay_effect_before": "発動前",
        "replay_effect_after": "発動後",
        "replay_again": "🔄 もう一度",
        "replay_first": "最初",
        "replay_prev": "1手戻る",
        "replay_play": "▶ 再生",
        "replay_pause": "⏸ 一時停止",
        "replay_next": "1手進む",
        "replay_last": "最後",
        "replay_log_head": "⚔ 戦闘ログ（クリックで移動）",
        "replay_steps_count": "{n} ステップ",
        "replay_opp_hero": "相手ヒーロー",
        "replay_my_hero": "自分ヒーロー",
        "replay_empty_board": "盤面ミニオンなし",
        "replay_tag_start": "開始",
        "replay_tag_soc": "開始時",
        "replay_tag_end": "決着",
        "replay_tag_me": "自",
        "replay_tag_opp": "敵",
        "replay_tag_avenge": "⚡ 仇討ち",
        "replay_tag_deathrattle": "💀 断末魔",
        "replay_tag_effect": "✨ 効果",
        "replay_msg_start": "戦闘開始（自 {my}体 vs 敵 {opp}体）",
        "replay_msg_soc": "戦闘開始時効果が発動",
        "replay_msg_win": "勝利！相手ヒーローに {dmg} ダメージ",
        "replay_msg_loss": "敗北…自ヒーローに {dmg} ダメージ",
        "replay_shield_pop": "🛡 盾割れ!",
        "replay_shield_pop_log": "✨ 盾割れ×{n}",
        "replay_multi_hit": "⚡ 複数ヒット({n}体)",
        "replay_float_avenge": "⚡ 仇討ち!",
        "replay_float_deathrattle": "💀 断末魔!",
        "replay_float_effect": "✨ 発動!",
        "replay_targets_count": "{n}体",
        "replay_effect_dmg_log": "⚡ {dmg}ダメージ",
        "replay_dead": "💀 撃破",
        "replay_summon": "✨ 召喚",
        "replay_summon_log": "✨ 召喚: {names}",
        "opp_board_label": "相手の盤面（{n}体）",
        "buff_tooltip_base": "基本 {atk}/{hp}",
        "buff_tooltip_total": "合計 {delta}",
        "buff_tooltip_magnetic": "超電磁",
        "buff_tooltip_section": "強化・付与効果（{n}件）",
        "buff_tooltip_more": "他 {n} 件（クリックで全件表示）",
        "buff_stats_increased": "攻撃力・体力が増加",
        "end_turn_header": "ターン終了時の状況",
        "modal_close_aria": "閉じる",
        "modal_hint": "背景クリック または Esc キーで閉じる",
        "ai_doc_title": "# バトルグラウンド振り返りログ（AI分析用）",
        "ai_dead": "脱落",
        "ai_gold_tag": "[金]",
        "ai_chosen_tag": "[選択]",
        "ai_locked_tag": "[ロック]",
        "ai_frozen_tag": "[凍結]",
        "ai_changed_tag": "[変更]",
        "ai_role_me": "[自]",
        "ai_role_opp": "[敵]",
        "ai_place_known": "最終順位: {place}{suffix}",
        "ai_place_unknown": "最終順位: 不明",
        "ai_game_header": "## 第 {game_idx} 試合｜{hero}｜{place}（全{turns}ターン / 最大★{max_tier}）",
        "ai_active_tribes_complete": "出現種族({cnt})",
        "ai_active_tribes_partial": "確認できた種族({cnt}/5)",
        "ai_banned_tribes_complete": "BAN種族({cnt})",
        "ai_banned_tribes_partial": "未出現/BAN候補({cnt})",
        "ai_tribes_line": "- {active_lbl}: {active_str} ｜ {ban_lbl}: {ban_str}",
        "ai_hero_rerolled_from": " ←リロール前:{prev}",
        "ai_hero_choices_line": "- ヒーロー選択肢: {choices}",
        "ai_up_cost": "UP費{cost}",
        "ai_up_cost_max": "UP費MAX",
        "ai_turn_header": "### T{turn}｜★{t_start}→★{t_end}{up_mark} ({up_cost})｜開始金 {gold}｜自ライフ {life}｜{opp}｜リロール {rerolls}回",
        "ai_timing_before_reroll": "リロール前",
        "ai_timing_after_reroll": "R{n}後",
        "ai_dg_line": "- 悪夢の恵み({timing}, 金{gold}): {opts}",
        "ai_discover_line": "- 発見({src}, {timing}, 金{gold}): {opts}",
        "ai_roll_initial": "R0(初期)",
        "ai_roll_line": "- {r_lbl} ({gold}) 酒場: {shop} ｜ 購入: {bought}",
        "ai_lobby_line": "- ロビー: {items}",
        "ai_opp_triples": "トリプル{n}",
        "ai_opp_hp_prefix": "ヒロパ:",
        "ai_opp_info": " ｜ 相手: {parts}",
        "ai_combat_win": "勝利(+{dmg})",
        "ai_combat_loss": "敗北(-{dmg})",
        "ai_combat_tie": "引き分け",
        "ai_combat_line": "- 戦闘: {res} ｜ 自ライフ {life}{opp_info}",
        "ai_opp_board_line": "  - 相手盤面(左→右,{n}体): {board}",
        "ai_my_hp_line": "  - 自分ヒロパ: {hp}",
        "ai_my_board_line": "  - 自分盤面(終了時★{tier}, 残金{gold}, 左→右,{n}体): {board}",
        "ai_hand_line": "  - 手札({n}枚): {hand}",
        "ai_end_turn_board_line": "- 終了時(★{tier}, 残金{gold}) 盤面(左→右,{n}体): {board}",
        "ai_catalog_title": "## 登場カード辞書（このログに出現したカードのみ）",
        "ai_cat_heroes": "### ヒーロー・ヒーローパワー",
        "ai_cat_hero_with_hp": "- {name} ({cid}): ヒロパ「{hp_name}」{hp_cost}{hp_text}",
        "ai_cat_minions": "### ミニオン",
        "ai_cat_spells": "### 酒場の呪文",
        "ai_cat_trinkets": "### 装飾品",
        "ai_cat_hero_powers": "### ヒーローパワー",
        "ai_cat_others": "### その他カード",
        "ai_cat_dark_gifts": "### 悪夢の恵み",
    },
    "en": {
        "unknown": "Unknown",
        "none": "None",
        "discover_default": "Discover",
        "trinket_lesser": "Lesser",
        "trinket_greater": "Greater",
        "tribe_sep": ", ",
        "kw_golden": "Golden",
        "kw_taunt": "Taunt",
        "kw_ds": "Divine Shield",
        "kw_reborn": "Reborn",
        "kw_poison": "Poisonous",
        "kw_venom": "Venomous",
        "kw_wf": "Windfury",
        "kw_stealth": "Stealth",
        "kw_resilient": "Resilient",
        "gold_title": "Gold {num}",
        "tier_cost_title": "Tavern upgrade cost at start of turn",
        "tier_cost_label": "Start Upgrade Cost",
        "tier_label": "Tavern Tier",
        "tier_val": "Start ★{start} → End ★{end}",
        "place_prefix": "Final Place: ",
        "place_incomplete_suffix": " (Incomplete)",
        "page_title_single": "Battlegrounds Review Log (Game {game_idx})",
        "page_title_multi": "Battlegrounds Review Log (By Reroll)",
        "nav_aria": "Game navigation",
        "nav_label": "Jump to:",
        "nav_toc": "Contents",
        "nav_place_prefix": "{place} · ",
        "nav_game_pill": "Game {game_idx} ({place_str}{turns}T)",
        "h1_title": "Battlegrounds Review Report",
        "toc_title_single": "Table of Contents (Game {game_idx})",
        "toc_title_multi": "Table of Contents ({count} Games)",
        "toc_dg_summary": " / Dark Gifts: {count}",
        "toc_ban_summary": " / Banned: {names}",
        "game_heading": "Game {game_idx}",
        "toc_game_meta": "{turns} Turns / Max ★{max_tier}{dg}{ban}",
        "toc_turn_title": "Game {game_idx} Turn {turn} (★{t_start}→★{t_end})",
        "back_to_toc": "↑ Top",
        "timing_before_reroll": "Before Reroll",
        "timing_after_reroll": "After Reroll #{n}",
        "gold_on_discover": "On Discover",
        "dg_header": "✦ Dark Gift (Discover · {timing})",
        "badge_chosen": "Picked",
        "discover_header": "🔎 Discover: {src} ({timing})",
        "active_tribes_complete": "Active Tribes ({cnt})",
        "active_tribes_partial": "Observed Tribes ({cnt}/5)",
        "banned_tribes_complete": "Banned Tribes ({cnt})",
        "banned_tribes_partial": "Unseen / Possible Bans ({cnt})",
        "tribe_note_complete": "* Power.log does not record banned tribes directly; inferred from single-tribe pool minions seen during the game.",
        "tribe_note_partial": "* Game ended early before all 5 tribes appeared in the log (inferred from observed single-tribe minions).",
        "tribe_section_title": "Tribe Pool / Bans",
        "hero_choices_title": "Starting Hero Choices",
        "badge_reroll_from": "Before Reroll",
        "badge_locked": "Locked",
        "gold_start_label": "Start",
        "reroll_meta": "Rerolls: {cnt}",
        "life_header_title": "Remaining life at start of turn (Health + Armor)",
        "life_label": "Life",
        "opp_preview_title": "This turn's opponent and Tavern Tier progression",
        "turn_heading": "Turn {turn}",
        "roll_initial": "Initial Shop (Before Reroll)",
        "roll_nth": "After Reroll #{n}",
        "gold_at_roll": "At Roll",
        "gold_after_action": "After Actions",
        "tavern_buff_label": "Tavern Buff",
        "tavern_buff_tribe_label": "Tavern ({tribe})",
        "tavern_spell_buff_label": "Tavern Spell",
        "tavern_buff_title": "Tavern buff during this roll",
        "tavern_spell_buff_title": "Tavern spell buff during this roll",
        "shop_lineup": "Tavern Offerings",
        "badge_frozen": "Frozen",
        "bought_in_roll": "Bought This Roll",
        "badge_bought": "Bought",
        "no_purchases": "None",
        "gold_end_label": "Left",
        "hp_changed_badge": "Changed",
        "hp_inline_label": "Hero Power",
        "side_me": "You",
        "side_opp": "Opp",
        "fallback_me": "You",
        "fallback_opp": "Opponent",
        "ghost": "Ghost",
        "chip_place": "Place {place}",
        "chip_tier": "Tier ★{start} → ★{end}{up}",
        "chip_hp": "Health {life}",
        "chip_triples": "Triples: {n}",
        "my_board_label": "Your Board ({n})",
        "no_minions": "No minions",
        "my_hand_label": "Your Hand ({n})",
        "no_hand": "Empty hand",
        "lb_summary": "Lobby Standings ({n} players: Place, Start/End Tier, Health, Triples, Trinkets)",
        "lb_col_place": "Place",
        "lb_col_hero": "Hero",
        "lb_col_tier": "Tavern Tier",
        "lb_col_hp": "Health / Armor",
        "lb_col_triples": "Triples",
        "lb_col_trinkets": "Trinkets",
        "lb_tag_me": "You",
        "lb_tag_opp": "Opponent",
        "lb_triples_val": "{n}",
        "combat_win": "Win (+{dmg})",
        "combat_loss": "Loss (-{dmg})",
        "combat_tie": "Tie",
        "combat_header": "⚔ Combat Result & Opponent",
        "replay_btn": "▶ Replay Combat ({n})",
        "replay_btn_no_atk": "▶ Replay Combat",
        "replay_modal_aria": "Combat Replay",
        "replay_prev_turn": "◀ Prev Turn",
        "replay_next_turn": "Next Turn ▶",
        "replay_turn_label": "Turn {turn}",
        "replay_game_turn_label": "Game {game} · Turn {turn}",
        "replay_shortcuts": "Space: Play/Pause · ←/→: Step · R: Replay hit · Esc: Close",
        "replay_phase_before": "Before",
        "replay_phase_after": "After",
        "replay_effect_before": "Before",
        "replay_effect_after": "After",
        "replay_again": "🔄 Replay Hit",
        "replay_first": "First",
        "replay_prev": "Prev",
        "replay_play": "▶ Play",
        "replay_pause": "⏸ Pause",
        "replay_next": "Next",
        "replay_last": "Last",
        "replay_log_head": "⚔ Combat Log (Click to jump)",
        "replay_steps_count": "{n} steps",
        "replay_opp_hero": "Opponent Hero",
        "replay_my_hero": "Your Hero",
        "replay_empty_board": "No minions on board",
        "replay_tag_start": "Start",
        "replay_tag_soc": "SoC",
        "replay_tag_end": "Finish",
        "replay_tag_me": "Me",
        "replay_tag_opp": "Opp",
        "replay_tag_avenge": "⚡ Avenge",
        "replay_tag_deathrattle": "💀 DR",
        "replay_tag_effect": "✨ Effect",
        "replay_msg_start": "Combat Start ({my} vs {opp})",
        "replay_msg_soc": "Start of Combat triggers",
        "replay_msg_win": "Victory! Dealt {dmg} damage to opponent",
        "replay_msg_loss": "Defeat… Took {dmg} damage",
        "replay_shield_pop": "🛡 Shield Pop!",
        "replay_shield_pop_log": "✨ Shield Pop×{n}",
        "replay_multi_hit": "⚡ Multi-hit ({n})",
        "replay_float_avenge": "⚡ Avenge!",
        "replay_float_deathrattle": "💀 Deathrattle!",
        "replay_float_effect": "✨ Trigger!",
        "replay_targets_count": "{n} targets",
        "replay_effect_dmg_log": "⚡ {dmg} dmg",
        "replay_dead": "💀 Killed",
        "replay_summon": "✨ Summoned",
        "replay_summon_log": "✨ Summoned: {names}",
        "opp_board_label": "Opponent's Board ({n})",
        "buff_tooltip_base": "Base {atk}/{hp}",
        "buff_tooltip_total": "Total {delta}",
        "buff_tooltip_magnetic": "Magnetic",
        "buff_tooltip_section": "Buffs & Enchantments ({n})",
        "buff_tooltip_more": "+{n} more (click card to view all)",
        "buff_stats_increased": "Increased stats",
        "end_turn_header": "End of Turn State",
        "modal_close_aria": "Close",
        "modal_hint": "Click backdrop or press Esc to close",
        "ai_doc_title": "# Battlegrounds Review Log (for AI Analysis)",
        "ai_dead": "Dead",
        "ai_gold_tag": "[Gold]",
        "ai_chosen_tag": "[Picked]",
        "ai_locked_tag": "[Locked]",
        "ai_frozen_tag": "[Frozen]",
        "ai_changed_tag": "[Changed]",
        "ai_role_me": "[Me]",
        "ai_role_opp": "[Opp]",
        "ai_place_known": "Final Place: {place}{suffix}",
        "ai_place_unknown": "Final Place: Unknown",
        "ai_game_header": "## Game {game_idx} | {hero} | {place} ({turns} Turns / Max ★{max_tier})",
        "ai_active_tribes_complete": "Active Tribes({cnt})",
        "ai_active_tribes_partial": "Observed Tribes({cnt}/5)",
        "ai_banned_tribes_complete": "Banned Tribes({cnt})",
        "ai_banned_tribes_partial": "Unseen/Possible Bans({cnt})",
        "ai_tribes_line": "- {active_lbl}: {active_str} | {ban_lbl}: {ban_str}",
        "ai_hero_rerolled_from": " <- Before Reroll: {prev}",
        "ai_hero_choices_line": "- Hero Choices: {choices}",
        "ai_up_cost": "Upgrade {cost}G",
        "ai_up_cost_max": "Upgrade MAX",
        "ai_turn_header": "### T{turn} | ★{t_start}→★{t_end}{up_mark} ({up_cost}) | Start Gold {gold} | Life {life} | {opp} | Rerolls {rerolls}",
        "ai_timing_before_reroll": "Before Reroll",
        "ai_timing_after_reroll": "After R{n}",
        "ai_dg_line": "- Dark Gift ({timing}, Gold {gold}): {opts}",
        "ai_discover_line": "- Discover ({src}, {timing}, Gold {gold}): {opts}",
        "ai_roll_initial": "R0(Init)",
        "ai_roll_line": "- {r_lbl} ({gold}) Shop: {shop} | Bought: {bought}",
        "ai_lobby_line": "- Lobby: {items}",
        "ai_opp_triples": "Triples:{n}",
        "ai_opp_hp_prefix": "HeroPower:",
        "ai_opp_info": " | Opp: {parts}",
        "ai_combat_win": "Win(+{dmg})",
        "ai_combat_loss": "Loss(-{dmg})",
        "ai_combat_tie": "Tie",
        "ai_combat_line": "- Combat: {res} | Life {life}{opp_info}",
        "ai_opp_board_line": "  - Opp Board (L→R, {n}): {board}",
        "ai_my_hp_line": "  - My Hero Power: {hp}",
        "ai_my_board_line": "  - My Board (End ★{tier}, Gold Left {gold}, L→R, {n}): {board}",
        "ai_hand_line": "  - Hand ({n}): {hand}",
        "ai_end_turn_board_line": "- End of Turn (★{tier}, Gold Left {gold}) Board (L→R, {n}): {board}",
        "ai_catalog_title": "## Card Glossary (Cards Appearing in This Log Only)",
        "ai_cat_heroes": "### Heroes & Hero Powers",
        "ai_cat_hero_with_hp": "- {name} ({cid}): Hero Power \"{hp_name}\" {hp_cost}{hp_text}",
        "ai_cat_minions": "### Minions",
        "ai_cat_spells": "### Tavern Spells",
        "ai_cat_trinkets": "### Trinkets",
        "ai_cat_hero_powers": "### Hero Powers",
        "ai_cat_others": "### Other Cards",
        "ai_cat_dark_gifts": "### Dark Gifts",
    },
}


def normalize_lang(lang):
    """言語コードを対応言語（ja / en）へ正規化する"""
    if lang and lang.lower() in SUPPORTED_LANGS:
        return lang.lower()
    return "ja"


def get_hs_locale(lang):
    """言語コードに対応する HearthstoneJSON ロケール名を返す"""
    return LANG_LOCALE_MAP.get(normalize_lang(lang), "jaJP")


def format_place(place, lang="ja"):
    """順位を言語ごとの表記（1位 / 1st 等）へ整形する"""
    if normalize_lang(lang) == "en":
        if 11 <= (place % 100) <= 13:
            suffix = "th"
        else:
            suffix = {1: "st", 2: "nd", 3: "rd"}.get(place % 10, "th")
        return f"{place}{suffix}"
    return f"{place}位"


def normalize_dark_gift_id(card_id):
    """エンチャントID等を基底の「悪夢の恵み」CardIDへ正規化する"""
    if not card_id:
        return ""
    m_edr = re.match(r"^EDR_100t(\d+)e\d*$", card_id)
    if m_edr:
        return f"BG36_MidGameEffect_000t{m_edr.group(1)}"
    if card_id.startswith("BG36_MidGameEffect_000t"):
        # 末尾の e / e2 / e3 を取り除いて基底スペルIDへ揃える
        return re.sub(r"e\d*$", "", card_id)
    return ""


def clean_card_text(raw_text, lang="ja"):
    """HearthstoneJSON のカードテキストから制御文字・HTMLタグ・テンプレート表記を整形する"""
    if not raw_text:
        return ""
    lang = normalize_lang(lang)
    text = raw_text.replace("[x]", "").replace("\xa0", " ")
    text = re.sub(r"<[^>]+>", "", text)
    if lang == "ja":
        text = re.sub(r"\s*\n+\s*", "", text)
        text = re.sub(r"（0[回枚]?）$", "", text).strip()
    else:
        text = re.sub(r"\s*\n+\s*", " ", text)
        text = re.sub(r"\s{2,}", " ", text)
        text = re.sub(r"\s*\(0\)$", "", text).strip()
    return text


def safe_int(value, default=0):
    """整数文字列を安全に int へ変換する（変換不能時は default を返す）"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_int_or_none(value):
    """整数文字列を安全に int へ変換する（変換不能時は None を返す）"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def ensure_parent_dir(file_path):
    """出力ファイルの親ディレクトリが存在しない場合は自動作成する"""
    parent = os.path.dirname(os.path.abspath(file_path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def lookup_card_entry(card_id, by_card_id):
    """CardID（ゴールデン _G を含む）からカタログエントリを解決する"""
    if not card_id:
        return None
    info = by_card_id.get(card_id)
    if info:
        return info
    if card_id.endswith("_G"):
        return by_card_id.get(card_id[:-2])
    return None


def lookup_card_name(card_id, by_card_id, fallback_name=""):
    """CardID から指定言語のカード名を解決し、未登録時のみフォールバック名を返す"""
    info = lookup_card_entry(card_id, by_card_id)
    if info and info.get("name"):
        return info["name"]
    return fallback_name or card_id or ""


def lookup_hero_name(entry, by_card_id, unknown_label, used_card_ids=None):
    """ヒーローエントリから指定言語のヒーロー名を解決する（カタログ優先・ログ名はフォールバック）"""
    if not entry:
        return unknown_label
    cid = entry.get("card_id", "")
    if cid:
        if used_card_ids is not None:
            used_card_ids.add(cid)
        info = lookup_card_entry(cid, by_card_id)
        if info and info.get("name"):
            return info["name"]
    if entry.get("name"):
        return entry["name"]
    return cid or unknown_label


def lookup_discover_source(disc_ev, discover_source_labels, by_card_id, default_label, used_card_ids=None):
    """発見イベントのソースカード名を指定言語で解決する（ゴールデン _G 対応）"""
    src_cid = disc_ev.get("source_cid", "")
    if src_cid in discover_source_labels:
        return discover_source_labels[src_cid]
    if src_cid:
        info = lookup_card_entry(src_cid, by_card_id)
        if info and info.get("name"):
            if used_card_ids is not None:
                used_card_ids.add(src_cid)
            return info["name"]
    if disc_ev.get("source_name"):
        return disc_ev["source_name"]
    return src_cid or default_label


def group_choice_events_by_roll(turn_data):
    """ターン内の悪夢の恵み・発見イベントを roll_index ごとに時系列順でまとめる"""
    events_by_roll = {}
    for dg_ev in turn_data.get("dark_gifts", []):
        events_by_roll.setdefault(dg_ev["roll_index"], []).append(("dg", dg_ev))
    for disc_ev in turn_data.get("discovers", []):
        events_by_roll.setdefault(disc_ev["roll_index"], []).append(("discover", disc_ev))
    for ev_list in events_by_roll.values():
        ev_list.sort(key=lambda item: item[1].get("seq", 0))
    return events_by_roll


def get_default_cache_dir():
    """カードマスタキャッシュの保存先ディレクトリを返す"""
    env_dir = os.environ.get("BG_REVIEW_CACHE_DIR")
    if env_dir:
        return os.path.expanduser(env_dir)
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return os.path.join(local_app_data, "bg_review", "cache")
    xdg_cache = os.environ.get("XDG_CACHE_HOME")
    if xdg_cache:
        return os.path.join(os.path.expanduser(xdg_cache), "bg_review")
    return os.path.join(os.path.expanduser("~"), ".cache", "bg_review")


def _build_catalog_from_cards(cards, lang="ja"):
    """HearthstoneJSON のカード配列から内部カタログ構造を構築する"""
    lang = normalize_lang(lang)
    race_labels = CARD_RACE_LABELS_BY_LANG[lang]
    catalog = {"dark_gifts": {}, "by_dbf_id": {}, "by_card_id": {}}
    for c in cards:
        cid = c.get("id", "")
        dbf_id = c.get("dbfId")
        name = c.get("name", "")
        text = clean_card_text(c.get("text", ""), lang=lang)
        ctype = c.get("type", "")
        raw_races = c.get("races") or ([c["race"]] if c.get("race") else [])
        tribes = [race_labels.get(r, r) for r in raw_races if r]
        entry = {
            "id": cid,
            "name": name or cid,
            "text": text,
            "type": ctype,
            "tier": c.get("techLevel"),
            "cost": c.get("cost"),
            "atk": c.get("attack"),
            "hp": c.get("health"),
            "tribes": tribes,
            "hero_power_dbf_id": c.get("heroPowerDbfId"),
        }
        rel_dbf = safe_int_or_none(c.get("battlegroundsRelatedCard"))
        if rel_dbf is not None:
            entry["related_card_dbf_id"] = rel_dbf
        if dbf_id is not None and cid:
            dbf_int = safe_int_or_none(dbf_id)
            if dbf_int is not None:
                catalog["by_dbf_id"][dbf_int] = entry
        if cid and name:
            catalog["by_card_id"][cid] = entry

    # 基底スペル（SPELL）を優先して登録し、該当スペルが無いIDのみ ENCHANTMENT で補完
    dg_db = catalog["dark_gifts"]
    for card_type in ("SPELL", "ENCHANTMENT"):
        for c in cards:
            cid = c.get("id", "")
            if c.get("type") != card_type:
                continue
            norm = normalize_dark_gift_id(cid)
            if not norm or norm in dg_db:
                continue
            name = c.get("name", cid)
            text = clean_card_text(c.get("text", ""), lang=lang)
            dg_db[norm] = (name, text)
    return catalog


def _load_catalog_cache(cache_path):
    """ローカルキャッシュファイルから (catalog, meta) を読み込む（失敗時は (None, None)）"""
    if not cache_path or not os.path.exists(cache_path):
        return None, None
    try:
        with gzip.open(cache_path, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        if not isinstance(payload, dict) or payload.get("version") != CATALOG_CACHE_VERSION:
            return None, None
        raw_cat = payload.get("catalog")
        if not isinstance(raw_cat, dict):
            return None, None
        catalog = {
            "dark_gifts": {
                k: (v[0], v[1])
                for k, v in raw_cat.get("dark_gifts", {}).items()
                if isinstance(v, list) and len(v) >= 2
            },
            "by_dbf_id": {
                int(k): v
                for k, v in raw_cat.get("by_dbf_id", {}).items()
                if safe_int_or_none(k) is not None
            },
            "by_card_id": dict(raw_cat.get("by_card_id", {})),
        }
        meta = {
            "fetched_at": float(payload.get("fetched_at", 0.0)),
            "etag": payload.get("etag"),
        }
        return catalog, meta
    except Exception:
        return None, None


def _save_catalog_cache(cache_path, catalog, etag=None):
    """構築済みカタログをローカルキャッシュへアトミックに書き出す"""
    if not cache_path:
        return
    tmp_path = None
    try:
        cache_dir = os.path.dirname(os.path.abspath(cache_path))
        os.makedirs(cache_dir, exist_ok=True)
        payload = {
            "version": CATALOG_CACHE_VERSION,
            "fetched_at": time.time(),
            "etag": etag,
            "catalog": {
                "dark_gifts": {k: [v[0], v[1]] for k, v in catalog.get("dark_gifts", {}).items()},
                "by_dbf_id": {str(k): v for k, v in catalog.get("by_dbf_id", {}).items()},
                "by_card_id": catalog.get("by_card_id", {}),
            },
        }
        fd, tmp_path = tempfile.mkstemp(prefix=".bg_review_cache_", suffix=".tmp", dir=cache_dir)
        os.close(fd)
        with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, cache_path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def fetch_card_catalog(
    lang="ja",
    use_cache=True,
    refresh_cache=False,
    offline=False,
    cache_dir=None,
    cache_ttl=CATALOG_CACHE_TTL_SECONDS,
):
    """HTML/Markdown生成時に HearthstoneJSON からカード・悪夢の恵み・装飾品マスタを一括取得する（ローカルキャッシュ対応）"""
    lang = normalize_lang(lang)
    hs_locale = get_hs_locale(lang)
    url = f"https://api.hearthstonejson.com/v1/latest/{hs_locale}/cards.json"
    empty_catalog = {"dark_gifts": {}, "by_dbf_id": {}, "by_card_id": {}}

    cache_path = None
    cached_catalog = None
    cached_meta = None
    if use_cache:
        resolved_cache_dir = cache_dir if cache_dir is not None else get_default_cache_dir()
        cache_path = os.path.join(resolved_cache_dir, f"cards_catalog_{hs_locale}.json.gz")
        cached_catalog, cached_meta = _load_catalog_cache(cache_path)

    if offline:
        if cached_catalog is not None:
            return cached_catalog
        print("注意: オフラインモードですがローカルキャッシュが見つかりません。CardIDで表示します。")
        return empty_catalog

    if (
        cached_catalog is not None
        and cached_meta is not None
        and not refresh_cache
        and (time.time() - cached_meta["fetched_at"]) < cache_ttl
    ):
        return cached_catalog

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept-Encoding": "gzip",
    }
    if cached_catalog is not None and cached_meta and cached_meta.get("etag") and not refresh_cache:
        headers["If-None-Match"] = cached_meta["etag"]

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            cards = json.loads(raw.decode("utf-8"))
            etag = resp.headers.get("ETag")

        catalog = _build_catalog_from_cards(cards, lang=lang)
        if use_cache and cache_path:
            _save_catalog_cache(cache_path, catalog, etag=etag)
        return catalog
    except urllib.error.HTTPError as e:
        if e.code == 304 and cached_catalog is not None:
            if use_cache and cache_path:
                _save_catalog_cache(cache_path, cached_catalog, etag=cached_meta.get("etag"))
            return cached_catalog
        if cached_catalog is not None:
            print(f"警告: HearthstoneJSON の更新取得に失敗しました（{e}）。ローカルキャッシュを使用します。")
            return cached_catalog
        print(f"警告: HearthstoneJSON からカードマスタの取得に失敗しました（{e}）。CardIDで表示します。")
        return empty_catalog
    except Exception as e:
        if cached_catalog is not None:
            print(f"警告: HearthstoneJSON の更新取得に失敗しました（{e}）。ローカルキャッシュを使用します。")
            return cached_catalog
        print(f"警告: HearthstoneJSON からカードマスタの取得に失敗しました（{e}）。CardIDで表示します。")
        return empty_catalog


def _sanitize_cache_card_id(card_id):
    """カードIDをキャッシュファイル名として安全な文字列へ正規化する"""
    if not card_id or not isinstance(card_id, str):
        return ""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", card_id.strip())
    if not cleaned or cleaned in (".", "..") or ".." in cleaned:
        return ""
    return cleaned


def _is_valid_image_bytes(data, ext):
    """ダウンロードしたバイト列が画像ファイルとして妥当か簡易検証する"""
    if not data or len(data) < 16:
        return False
    ext_l = (ext or "").lower()
    if ext_l == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext_l in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext_l == ".webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def _get_image_cache_root(cache_dir=None):
    """カード画像ローカルキャッシュのルートディレクトリを返す"""
    resolved_cache_dir = cache_dir if cache_dir is not None else get_default_cache_dir()
    return os.path.join(resolved_cache_dir, "images")


def _load_image_missing_cache(cache_root, now=None):
    """404 だった画像キーのネガティブキャッシュを読み込む（期限切れエントリは除外）"""
    missing_path = os.path.join(cache_root, "missing_cache.json")
    if not os.path.isfile(missing_path):
        return {}
    if now is None:
        now = time.time()
    try:
        with open(missing_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if not isinstance(payload, dict):
            return {}
        entries = payload.get("missing", payload)
        if not isinstance(entries, dict):
            return {}
        valid = {}
        for k, ts in entries.items():
            if isinstance(k, str) and isinstance(ts, (int, float)):
                if (now - ts) < IMAGE_MISSING_CACHE_TTL_SECONDS:
                    valid[k] = ts
        return valid
    except Exception:
        return {}


def _save_image_missing_cache(cache_root, missing_map):
    """404 画像キーのネガティブキャッシュを原子的に保存する"""
    try:
        os.makedirs(cache_root, exist_ok=True)
        missing_path = os.path.join(cache_root, "missing_cache.json")
        fd, tmp_path = tempfile.mkstemp(prefix=".img_missing_", suffix=".tmp", dir=cache_root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "missing": missing_map}, f, ensure_ascii=False)
            os.replace(tmp_path, missing_path)
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
    except Exception:
        pass


def _build_image_candidates(card_id, hs_locale, is_hero=False):
    """カードの画像キャッシュ候補 [(rel_key, remote_url), ...] を優先順で返す"""
    safe_id = _sanitize_cache_card_id(card_id)
    if not safe_id:
        return []
    bgs_base = f"https://art.hearthstonejson.com/v1/bgs/latest/{hs_locale}/256x"
    render_base = f"https://art.hearthstonejson.com/v1/render/latest/{hs_locale}/256x"
    art_base = "https://art.hearthstonejson.com/v1/256x"
    if is_hero:
        return [
            (f"render/{hs_locale}/256x/{safe_id}.png", f"{render_base}/{card_id}.png"),
            (f"bgs/{hs_locale}/256x/{safe_id}.png", f"{bgs_base}/{card_id}.png"),
            (f"art/256x/{safe_id}.jpg", f"{art_base}/{card_id}.jpg"),
        ]
    cands = [
        (f"bgs/{hs_locale}/256x/{safe_id}.png", f"{bgs_base}/{card_id}.png"),
        (f"render/{hs_locale}/256x/{safe_id}.png", f"{render_base}/{card_id}.png"),
    ]
    if card_id.endswith("_G") and len(card_id) > 2:
        base_cid = card_id[:-2]
        safe_base = _sanitize_cache_card_id(base_cid)
        if safe_base:
            cands.append((f"bgs/{hs_locale}/256x/{safe_base}.png", f"{bgs_base}/{base_cid}.png"))
    cands.append((f"art/256x/{safe_id}.jpg", f"{art_base}/{card_id}.jpg"))
    return cands


def _build_art_candidates(card_id):
    """戦闘リプレイ用カードアート（JPG）のキャッシュ候補 [(rel_key, remote_url), ...] を返す"""
    safe_id = _sanitize_cache_card_id(card_id)
    if not safe_id:
        return []
    art_base = "https://art.hearthstonejson.com/v1/256x"
    cands = [(f"art/256x/{safe_id}.jpg", f"{art_base}/{card_id}.jpg")]
    if card_id.endswith("_G") and len(card_id) > 2:
        base_cid = card_id[:-2]
        safe_base = _sanitize_cache_card_id(base_cid)
        if safe_base:
            cands.append((f"art/256x/{safe_base}.jpg", f"{art_base}/{base_cid}.jpg"))
    return cands


def _image_cache_local_path(cache_root, rel_key):
    return os.path.join(cache_root, *rel_key.split("/"))


def _is_cached_image_file_ready(local_path):
    try:
        return os.path.isfile(local_path) and os.path.getsize(local_path) >= 16
    except OSError:
        return False


def _save_image_file_atomic(local_path, data):
    parent = os.path.dirname(local_path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".img_", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp_path, local_path)
        return True
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def _stage_output_image_file(src_path, dst_path):
    """共通キャッシュ画像を出力HTML横の img_cache へハードリンク（別ドライブ時はコピー）で配置する"""
    try:
        if os.path.isfile(dst_path):
            try:
                if os.path.samefile(src_path, dst_path):
                    return True
            except OSError:
                pass
            src_st = os.stat(src_path)
            dst_st = os.stat(dst_path)
            if src_st.st_size == dst_st.st_size and int(src_st.st_mtime) == int(dst_st.st_mtime):
                return True

        parent = os.path.dirname(dst_path)
        os.makedirs(parent, exist_ok=True)
        # 一時ファイル名でリンク／コピーしてから os.replace することで原子的かつ安全に更新する
        fd, tmp_path = tempfile.mkstemp(prefix=".stage_", suffix=".tmp", dir=parent)
        os.close(fd)
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        try:
            try:
                os.link(src_path, tmp_path)
            except OSError:
                shutil.copy2(src_path, tmp_path)
            os.replace(tmp_path, dst_path)
            return True
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            return False
    except OSError:
        return False


def sync_card_image_cache(
    card_requests,
    art_card_ids=None,
    lang="ja",
    cache_dir=None,
    refresh_cache=False,
    offline=False,
    max_workers=IMAGE_DOWNLOAD_MAX_WORKERS,
    refreshed_keys=None,
    output_image_dir=None,
    output_rel_prefix=HTML_LOCAL_IMAGE_DIRNAME,
):
    """HTML表示に必要なカード画像・リプレイ用アート画像をローカルキャッシュへ同期し、参照パス（相対パスまたは file:// URI）を返す。

    art.hearthstonejson.com はローカルHTML (file://) のように Referer なしで Sec-Fetch-Site: cross-site を
    送るブラウザリクエストを HTTP 403 で拒否するため、Python 側から事前取得してローカルキャッシュを参照する。
    output_image_dir が指定された場合は、出力HTML横の img_cache/ へハードリンク（別ドライブ時はコピー）し、
    OSアカウント名や絶対パスを含まない相対パス（img_cache/...）を返す。
    """
    lang = normalize_lang(lang)
    hs_locale = get_hs_locale(lang)
    cache_root = _get_image_cache_root(cache_dir)

    norm_card_reqs = []
    seen_card_reqs = set()
    for cid, is_hero in (card_requests or ()):
        if not cid:
            continue
        key = (str(cid), bool(is_hero))
        if key not in seen_card_reqs:
            seen_card_reqs.add(key)
            norm_card_reqs.append(key)

    norm_art_cids = []
    seen_art_cids = set()
    for cid in (art_card_ids or ()):
        if not cid:
            continue
        scid = str(cid)
        if scid not in seen_art_cids:
            seen_art_cids.add(scid)
            norm_art_cids.append(scid)

    if not norm_card_reqs and not norm_art_cids:
        return {}, {}

    rel_prefix = (output_rel_prefix or HTML_LOCAL_IMAGE_DIRNAME).strip("/")

    def _finalize_ref(rel_key, local_path):
        if output_image_dir is not None:
            dst_path = _image_cache_local_path(output_image_dir, rel_key)
            if _stage_output_image_file(local_path, dst_path):
                return f"{rel_prefix}/{rel_key}"
            return None
        return pathlib.Path(local_path).resolve().as_uri()

    now = time.time()
    already_refreshed = refreshed_keys if refreshed_keys is not None else set()
    clear_missing = bool(refresh_cache and not already_refreshed)
    missing_map = {} if clear_missing else _load_image_missing_cache(cache_root, now=now)
    missing_dirty = bool(clear_missing and os.path.isfile(os.path.join(cache_root, "missing_cache.json")))

    if offline:
        card_ref_map = {}
        for cid, is_hero in norm_card_reqs:
            for rel_key, _ in _build_image_candidates(cid, hs_locale, is_hero=is_hero):
                local_path = _image_cache_local_path(cache_root, rel_key)
                if _is_cached_image_file_ready(local_path):
                    ref = _finalize_ref(rel_key, local_path)
                    if ref:
                        card_ref_map[(cid, is_hero)] = ref
                        break
                elif output_image_dir is not None:
                    out_local = _image_cache_local_path(output_image_dir, rel_key)
                    if _is_cached_image_file_ready(out_local):
                        card_ref_map[(cid, is_hero)] = f"{rel_prefix}/{rel_key}"
                        break
        art_ref_map = {}
        for cid in norm_art_cids:
            for rel_key, _ in _build_art_candidates(cid):
                local_path = _image_cache_local_path(cache_root, rel_key)
                if _is_cached_image_file_ready(local_path):
                    ref = _finalize_ref(rel_key, local_path)
                    if ref:
                        art_ref_map[cid] = ref
                        break
                elif output_image_dir is not None:
                    out_local = _image_cache_local_path(output_image_dir, rel_key)
                    if _is_cached_image_file_ready(out_local):
                        art_ref_map[cid] = f"{rel_prefix}/{rel_key}"
                        break
        return card_ref_map, art_ref_map

    try:
        os.makedirs(cache_root, exist_ok=True)
    except OSError as e:
        print(f"警告: 画像キャッシュディレクトリを作成できませんでした（{e}）。オンラインURLで出力します。")
        return {}, {}
    key_locks = {}
    state_lock = threading.Lock()
    stats = {"downloaded": 0, "errors": 0}

    def _get_key_lock(rel_key):
        with state_lock:
            lk = key_locks.get(rel_key)
            if lk is None:
                lk = threading.Lock()
                key_locks[rel_key] = lk
            return lk

    def _ensure_candidate(rel_key, url):
        nonlocal missing_dirty
        local_path = _image_cache_local_path(cache_root, rel_key)
        lk = _get_key_lock(rel_key)
        with lk:
            need_force_refresh = refresh_cache and (rel_key not in already_refreshed)
            if not need_force_refresh:
                if _is_cached_image_file_ready(local_path):
                    return local_path
                with state_lock:
                    if rel_key in missing_map:
                        return None

            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            ext = os.path.splitext(rel_key)[1]
            try:
                with urllib.request.urlopen(req, timeout=IMAGE_DOWNLOAD_TIMEOUT) as resp:
                    data = resp.read()
                if _is_valid_image_bytes(data, ext) and _save_image_file_atomic(local_path, data):
                    with state_lock:
                        if rel_key in missing_map:
                            missing_map.pop(rel_key, None)
                            missing_dirty = True
                        stats["downloaded"] += 1
                        if refresh_cache:
                            already_refreshed.add(rel_key)
                    return local_path
                with state_lock:
                    stats["errors"] += 1
                return local_path if _is_cached_image_file_ready(local_path) else None
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    with state_lock:
                        missing_map[rel_key] = time.time()
                        missing_dirty = True
                        if refresh_cache:
                            already_refreshed.add(rel_key)
                    return None
                with state_lock:
                    stats["errors"] += 1
                return local_path if _is_cached_image_file_ready(local_path) else None
            except Exception:
                with state_lock:
                    stats["errors"] += 1
                return local_path if _is_cached_image_file_ready(local_path) else None

    def _resolve_card(item):
        cid, is_hero = item
        for rel_key, url in _build_image_candidates(cid, hs_locale, is_hero=is_hero):
            local_path = _ensure_candidate(rel_key, url)
            if local_path:
                return (item, (rel_key, local_path))
        return (item, None)

    def _resolve_art(cid):
        for rel_key, url in _build_art_candidates(cid):
            local_path = _ensure_candidate(rel_key, url)
            if local_path:
                return (cid, (rel_key, local_path))
        return (cid, None)

    # キャッシュ済みでネットワーク不要な項目を先に解決し、未取得のみ並列ダウンロードする
    card_resolved = {}
    pending_cards = []
    for item in norm_card_reqs:
        cid, is_hero = item
        found = None
        needs_fetch = False
        for rel_key, _ in _build_image_candidates(cid, hs_locale, is_hero=is_hero):
            if refresh_cache and (rel_key not in already_refreshed):
                needs_fetch = True
                break
            local_path = _image_cache_local_path(cache_root, rel_key)
            if _is_cached_image_file_ready(local_path):
                found = (rel_key, local_path)
                break
            if rel_key not in missing_map:
                needs_fetch = True
                break
        if found:
            card_resolved[item] = found
        elif needs_fetch:
            pending_cards.append(item)

    art_resolved = {}
    pending_arts = []
    for cid in norm_art_cids:
        found = None
        needs_fetch = False
        for rel_key, _ in _build_art_candidates(cid):
            if refresh_cache and (rel_key not in already_refreshed):
                needs_fetch = True
                break
            local_path = _image_cache_local_path(cache_root, rel_key)
            if _is_cached_image_file_ready(local_path):
                found = (rel_key, local_path)
                break
            if rel_key not in missing_map:
                needs_fetch = True
                break
        if found:
            art_resolved[cid] = found
        elif needs_fetch:
            pending_arts.append(cid)

    total_pending = len(pending_cards) + len(pending_arts)
    if total_pending > 0:
        workers = max(1, min(max_workers, total_pending))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            card_futs = [executor.submit(_resolve_card, item) for item in pending_cards]
            art_futs = [executor.submit(_resolve_art, cid) for cid in pending_arts]
            for fut in concurrent.futures.as_completed(card_futs):
                item, res = fut.result()
                if res:
                    card_resolved[item] = res
            for fut in concurrent.futures.as_completed(art_futs):
                cid, res = fut.result()
                if res:
                    art_resolved[cid] = res

    if missing_dirty:
        _save_image_missing_cache(cache_root, missing_map)

    card_ref_map = {}
    for item, (rel_key, local_path) in card_resolved.items():
        ref = _finalize_ref(rel_key, local_path)
        if ref:
            card_ref_map[item] = ref

    art_ref_map = {}
    for cid, (rel_key, local_path) in art_resolved.items():
        ref = _finalize_ref(rel_key, local_path)
        if ref:
            art_ref_map[cid] = ref

    if stats["downloaded"] > 0:
        print(
            f"カード画像をローカルキャッシュに保存しました: 新規 {stats['downloaded']} 枚"
            f"（{os.path.abspath(cache_root)}）"
        )
    elif stats["errors"] > 0 and len(card_ref_map) < len(norm_card_reqs):
        print(
            f"警告: 一部のカード画像の取得に失敗しました（取得済み {len(card_ref_map)}/{len(norm_card_reqs)} 枚）。"
        )

    return card_ref_map, art_ref_map


def _collect_replay_art_cids(combat_replays_map):
    """戦闘リプレイデータ内で参照される全ヒーロー・ミニオンの CardID を収集する"""
    cids = set()
    if not combat_replays_map:
        return cids
    for rep in combat_replays_map.values():
        if not isinstance(rep, dict):
            continue
        for hk in ("myHero", "oppHero", "my_hero", "opp_hero"):
            hero = rep.get(hk)
            if isinstance(hero, dict) and hero.get("cid"):
                cids.add(hero["cid"])
        for step in rep.get("steps") or ():
            if not isinstance(step, dict):
                continue
            if step.get("sCid"):
                cids.add(step["sCid"])
            for bk in ("my", "opp", "myBefore", "oppBefore", "myAfter", "oppAfter", "my_board", "opp_board"):
                for m in step.get(bk) or ():
                    if isinstance(m, dict) and m.get("cid"):
                        cids.add(m["cid"])
    return cids


def _collect_power_logs_in_dir(base_dir):
    """指定ディレクトリ（Logs または Hearthstone インストール先）配下の Power.log 一覧を収集する"""
    if not base_dir:
        return []
    expanded = os.path.expanduser(base_dir)
    if not os.path.isdir(expanded):
        return []

    logs = []
    seen = set()

    def _add_log(path):
        if os.path.isfile(path):
            norm = os.path.normcase(os.path.abspath(path))
            if norm not in seen:
                seen.add(norm)
                logs.append(path)

    search_dirs = [expanded]
    nested_logs = os.path.join(expanded, "Logs")
    if os.path.isdir(nested_logs):
        search_dirs.append(nested_logs)

    for d in search_dirs:
        for path in glob.glob(os.path.join(d, "Hearthstone_*", "Power.log")):
            _add_log(path)
        _add_log(os.path.join(d, "Power.log"))

    return logs


def _detect_running_hearthstone_dirs():
    """起動中の Hearthstone プロセスからインストールディレクトリを検出する（失敗時は空リスト）"""
    dirs = []
    seen = set()

    def _add_dir(d):
        if not d:
            return
        d = d.strip().strip('"')
        if not d:
            return
        norm = os.path.normcase(os.path.abspath(d))
        if norm not in seen:
            seen.add(norm)
            dirs.append(d)

    if os.name == "nt":
        try:
            import ctypes
            import ctypes.wintypes as wt

            TH32CS_SNAPPROCESS = 0x00000002
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wt.DWORD),
                    ("cntUsage", wt.DWORD),
                    ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wt.DWORD),
                    ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD),
                    ("pcPriClassBase", wt.LONG),
                    ("dwFlags", wt.DWORD),
                    ("szExeFile", wt.WCHAR * 260),
                ]

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
            k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
            k32.Process32FirstW.restype = wt.BOOL
            k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            k32.Process32NextW.restype = wt.BOOL
            k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            k32.OpenProcess.restype = wt.HANDLE
            k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
            k32.QueryFullProcessImageNameW.restype = wt.BOOL
            k32.QueryFullProcessImageNameW.argtypes = [
                wt.HANDLE,
                wt.DWORD,
                wt.LPWSTR,
                ctypes.POINTER(wt.DWORD),
            ]
            k32.CloseHandle.restype = wt.BOOL
            k32.CloseHandle.argtypes = [wt.HANDLE]

            snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
            if snap and snap != INVALID_HANDLE_VALUE:
                try:
                    pe = PROCESSENTRY32W()
                    pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                    ok = k32.Process32FirstW(snap, ctypes.byref(pe))
                    while ok:
                        if pe.szExeFile.lower() == "hearthstone.exe":
                            h_proc = k32.OpenProcess(
                                PROCESS_QUERY_LIMITED_INFORMATION, False, pe.th32ProcessID
                            )
                            if h_proc:
                                try:
                                    buf = ctypes.create_unicode_buffer(4096)
                                    size = wt.DWORD(len(buf))
                                    if k32.QueryFullProcessImageNameW(
                                        h_proc, 0, buf, ctypes.byref(size)
                                    ):
                                        _add_dir(os.path.dirname(buf.value))
                                finally:
                                    k32.CloseHandle(h_proc)
                        ok = k32.Process32NextW(snap, ctypes.byref(pe))
                finally:
                    k32.CloseHandle(snap)
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            import subprocess

            res = subprocess.run(
                ["ps", "-axo", "comm="],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if res.returncode == 0:
                marker = "/hearthstone.app/contents/macos/hearthstone"
                for line in res.stdout.splitlines():
                    p = line.strip()
                    idx = p.lower().find(marker)
                    if idx > 0:
                        _add_dir(p[:idx])
        except Exception:
            pass

    return dirs


def _detect_hearthstone_install_dirs_from_registry():
    """Windows レジストリのアンインストール情報から Hearthstone のインストール先を取得する"""
    if os.name != "nt":
        return []
    dirs = []
    seen = set()
    try:
        import winreg

        subkeys = (
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Hearthstone",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Hearthstone",
        )
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for sub in subkeys:
                try:
                    with winreg.OpenKey(root, sub) as key:
                        val, _ = winreg.QueryValueEx(key, "InstallLocation")
                        if isinstance(val, str):
                            cleaned = val.strip().strip('"')
                            if cleaned:
                                norm = os.path.normcase(os.path.abspath(cleaned))
                                if norm not in seen:
                                    seen.add(norm)
                                    dirs.append(cleaned)
                except OSError:
                    continue
    except Exception:
        pass
    return dirs


def _collect_unique_power_logs(candidate_dirs):
    """複数候補ディレクトリから Power.log を重複排除して収集する"""
    logs = []
    seen = set()
    for base_dir in candidate_dirs:
        for path in _collect_power_logs_in_dir(base_dir):
            norm = os.path.normcase(os.path.abspath(path))
            if norm not in seen:
                seen.add(norm)
                logs.append(path)
    return logs


def find_latest_power_log(log_dir=None):
    """指定ディレクトリ・環境変数・起動中プロセス・レジストリ・標準インストール先から最新の Power.log を検出する"""
    if log_dir is not None:
        logs = _collect_power_logs_in_dir(log_dir)
        return max(logs, key=os.path.getmtime) if logs else None

    env_dir = os.environ.get("HEARTHSTONE_LOG_DIR")
    if env_dir:
        env_logs = _collect_power_logs_in_dir(env_dir)
        if env_logs:
            return max(env_logs, key=os.path.getmtime)

    # 起動中の Hearthstone プロセスがある場合はそのインストール先のログを最優先
    running_dirs = _detect_running_hearthstone_dirs()
    if running_dirs:
        running_logs = _collect_unique_power_logs(running_dirs)
        if running_logs:
            return max(running_logs, key=os.path.getmtime)

    candidate_dirs = []
    if os.name == "nt":
        candidate_dirs.extend(_detect_hearthstone_install_dirs_from_registry())
        candidate_dirs.extend([
            r"C:\Program Files (x86)\Hearthstone\Logs",
            r"C:\Program Files\Hearthstone\Logs",
        ])
    elif sys.platform == "darwin":
        candidate_dirs.extend([
            "/Applications/Hearthstone/Logs",
            os.path.expanduser("~/Library/Preferences/Blizzard/Hearthstone/Logs"),
        ])
    else:
        candidate_dirs.extend([
            r"C:\Program Files (x86)\Hearthstone\Logs",
            "/Applications/Hearthstone/Logs",
        ])

    logs = _collect_unique_power_logs(candidate_dirs)
    if not logs:
        return None
    return max(logs, key=os.path.getmtime)


class _LogLineRange:
    """Power.log の指定バイト範囲を行単位で反復するコンテキストマネージャ"""

    def __init__(self, log_path, start_offset=0, end_offset=None):
        self.log_path = log_path
        self.start_offset = start_offset or 0
        self.end_offset = end_offset
        self._fp = None

    def __enter__(self):
        if not self.start_offset and self.end_offset is None:
            self._fp = open(self.log_path, encoding="utf-8", errors="ignore")
            return self._fp
        self._fp = open(self.log_path, "rb")
        if self.start_offset:
            self._fp.seek(self.start_offset)
        return self._iter_binary_lines()

    def _iter_binary_lines(self):
        fp = self._fp
        end_offset = self.end_offset
        pos = self.start_offset
        for raw_bytes in fp:
            if end_offset is not None and pos >= end_offset:
                break
            line_len = len(raw_bytes)
            if end_offset is not None and pos + line_len > end_offset:
                raw_bytes = raw_bytes[: end_offset - pos]
            pos += line_len
            yield raw_bytes.decode("utf-8", errors="ignore")

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._fp is not None:
            self._fp.close()
            self._fp = None


def parse_power_log(log_path, start_offset=0, end_offset=None):
    """実ログ仕様に合わせてターン・リロール別の酒場提示・購入・所持金・恵み・終了時盤面/手札を抽出する"""
    games = []
    current_game = None
    entities = {}
    attached_by_target = {}  # {target_eid: {enchant_eid: None}}
    my_pid = None
    bob_pid = None
    my_name = None
    my_hero_eid = None
    is_recruit_phase = False
    current_turn = 0
    active_entity_id = None

    # 所持金追跡用の状態変数
    resources = 0
    resources_used = 0
    temp_resources = 0
    in_reroll_block = False

    # 酒場バフ追跡用の状態変数
    shop_buff_eids = set()
    tavern_spell_atk = 0
    tavern_spell_hp = 0

    # リロール・凍結追跡用の状態変数
    active_tavern_eids = {}  # 現在酒場(PLAY)に並んでいる {eid: card_id}
    frozen_from_prev_turn = []  # 前ターン終了時に凍結していた card_id リスト
    need_new_roll = False    # カードが流された直後かどうかのフラグ

    # 悪夢の恵み・発見選択肢追跡用
    pending_choices = {}
    current_choice = None
    current_chosen_id = None
    choice_seq = 0

    # 対戦相手・戦闘・リーダーボード追跡用
    in_my_player_block = False
    next_opp_pid = None
    prev_lb_tiers_end = {}
    combat_snap_done = False
    opp_combat_hero_eid = None
    combat_hero_attacker = None  # "ME" | "OPP" | None
    combat_dmg = 0
    combat_opp_board_snap = []
    combat_opp_hero_snap = None
    combat_opp_hero_powers_snap = []
    combat_my_hp_before = None
    board_visual_state = 1
    block_stack = []
    combat_replay_active = False
    combat_replay_frozen = False
    combat_replay_started = False
    combat_replay_steps = []
    combat_replay_attack_stack = []
    combat_replay_trigger_stack = []
    combat_replay_pending_dmg = None
    combat_replay_my_hero_snap = None
    combat_replay_opp_hero_snap = None

    re_player = re.compile(r"Player EntityID=(\d+) PlayerID=(\d+) GameAccountId=\[hi=\d+ lo=(\d+)\]")
    re_player_name = re.compile(r"PlayerID=(\d+), PlayerName=(.+)")
    re_game_type = re.compile(r"^GameType=(\S+)")
    re_full_entity = re.compile(r"FULL_ENTITY - (?:Creating|Updating).*?(?:ID=|id=)(\d+).*?CardID=([^\s\]]*)")
    re_show_entity = re.compile(r"SHOW_ENTITY - Updating Entity=(?:\[.*?id=(\d+).*?\]|(\d+))\s+CardID=([^\s\]]*)")
    re_change_entity = re.compile(r"CHANGE_ENTITY - Updating Entity=(?:\[.*?id=(\d+).*?\]|(\d+))\s+CardID=([^\s\]]*)")
    re_tag_change = re.compile(r"TAG_CHANGE Entity=(?:\[.*?id=(\d+).*?\]|(.+?))\s+tag=(\S+)\s+value=(\S+)")
    re_sub_tag = re.compile(r"^tag=(\S+)\s+value=(\S+)")
    re_choice_id = re.compile(r"id=(\d+)")
    re_ref_card_id = re.compile(r"cardId=([^\s\]]*)")
    re_entity_name = re.compile(r"\[entityName=(.+?) id=(\d+) ")
    re_block_start = re.compile(r"BLOCK_START BlockType=(\S+)\s+Entity=(?:\[.*?id=(\d+).*?\]|(\S+))")
    re_trigger_kw = re.compile(r"TriggerKeyword=(\S+)")
    re_meta_data = re.compile(r"META_DATA - Meta=(\S+)\s+Data=(\d+)\s+(?:InfoCount|Info)=(\d+)")
    re_meta_info = re.compile(r"Info\[\d+\]\s*=\s*(?:\[.*?id=(\d+).*?\]|(\d+))")
    re_hide_entity = re.compile(r"HIDE_ENTITY - Entity=(?:\[.*?id=(\d+).*?\]|(\d+))")

    def current_gold():
        return max(0, resources + temp_resources - resources_used)

    def current_max_gold():
        return max(resources + temp_resources, current_gold())

    def get_entity(eid):
        if eid not in entities:
            entities[eid] = {
                "id": eid,
                "card_id": "",
                "name": "",
                "zone": "",
                "controller": "",
                "card_type": "",
                "atk": 0,
                "health": 0,
                "damage": 0,
                "armor": 0,
                "cost": None,
                "zone_pos": 0,
                "frozen": 0,
                "premium": 0,
                "taunt": 0,
                "divine_shield": 0,
                "reborn": 0,
                "poisonous": 0,
                "venomous": 0,
                "windfury": 0,
                "stealth": 0,
                "resilient": 0,
                "avenge": 0,
                "player_id": "",
                "tech_level": 1,
                "place": 0,
                "triples": 0,
                "trinket1": 0,
                "trinket2": 0,
                "transient": 0,
                "attached": "",
                "dark_gifts": [],
                "card_history": [],
                "locked_hero": 0,
                "is_pool_minion": 0,
                "entered_play": False,
                "subsets": set(),
                "script_num_1": None,
                "script_num_2": None,
                "enchantment_invisible": 0,
                "creator_dbf_id": 0,
                "magnetic": 0,
                "modular_part_1": 0,
                "modular_part_2": 0,
                "was_in_tavern": False,
                "offered_recorded": False,
                "bought_recorded": False,
            }
        return entities[eid]

    def record_card_id(ent, card_id):
        if not card_id:
            return
        ent["card_id"] = card_id
        if not ent["card_history"] or ent["card_history"][-1] != card_id:
            ent["card_history"].append(card_id)
        if card_id == "BG_ShopBuff" or card_id in SHOP_BUFF_TRIBE_BY_CARD_ID:
            shop_buff_eids.add(ent["id"])

    def add_dark_gift(ent, dg_cid):
        norm = normalize_dark_gift_id(dg_cid)
        if norm and norm not in ent["dark_gifts"]:
            ent["dark_gifts"].append(norm)

    def apply_entity_tag(ent, tag, value):
        if tag == "ZONE":
            ent["zone"] = value
            if value == "PLAY":
                ent["entered_play"] = True
        elif tag == "CONTROLLER":
            ent["controller"] = value
        elif tag == "CARDTYPE":
            ent["card_type"] = value
        elif tag == "ATK":
            ent["atk"] = safe_int(value, ent["atk"])
        elif tag == "HEALTH":
            ent["health"] = safe_int(value, ent["health"])
        elif tag == "DAMAGE":
            old_dmg = ent["damage"]
            new_dmg = safe_int(value, ent["damage"])
            ent["damage"] = new_dmg
            if (
                combat_replay_active
                and not combat_replay_frozen
                and not combat_replay_attack_stack
                and combat_replay_trigger_stack
                and new_dmg > old_dmg
            ):
                td = combat_replay_trigger_stack[-1]["tag_damages"]
                td[ent["id"]] = td.get(ent["id"], 0) + (new_dmg - old_dmg)
        elif tag == "ARMOR":
            ent["armor"] = safe_int(value, ent["armor"])
        elif tag == "COST":
            cost_val = safe_int_or_none(value)
            if cost_val is not None:
                ent["cost"] = cost_val
        elif tag == "ZONE_POSITION":
            ent["zone_pos"] = safe_int(value, ent["zone_pos"])
        elif tag == "FROZEN":
            ent["frozen"] = safe_int(value, ent["frozen"])
        elif tag == "PREMIUM":
            ent["premium"] = safe_int(value, ent["premium"])
        elif tag == "TAUNT":
            ent["taunt"] = safe_int(value, ent["taunt"])
        elif tag == "DIVINE_SHIELD":
            old_ds = ent["divine_shield"]
            new_ds = safe_int(value, ent["divine_shield"])
            ent["divine_shield"] = new_ds
            if (
                combat_replay_active
                and not combat_replay_frozen
                and old_ds == 1
                and new_ds == 0
            ):
                if combat_replay_attack_stack:
                    combat_replay_attack_stack[-1]["shield_pops"].append(ent["id"])
                elif combat_replay_trigger_stack:
                    combat_replay_trigger_stack[-1]["shield_pops"].append(ent["id"])
        elif tag == "REBORN":
            ent["reborn"] = safe_int(value, ent["reborn"])
        elif tag == "POISONOUS":
            ent["poisonous"] = safe_int(value, ent["poisonous"])
        elif tag == "VENOMOUS":
            ent["venomous"] = safe_int(value, ent["venomous"])
        elif tag == "WINDFURY":
            ent["windfury"] = safe_int(value, ent["windfury"])
        elif tag == "STEALTH":
            ent["stealth"] = safe_int(value, ent["stealth"])
        elif tag == "KEYWORD_RESILIENT":
            ent["resilient"] = safe_int(value, ent["resilient"])
        elif tag in ("AVENGE", "AVENGE_DEFAULT", "AVENGE_CURRENT", "2129", "2130", "2131"):
            if tag in ("AVENGE_CURRENT", "2131") or safe_int(value, 0) > 0:
                ent["avenge"] = 1
        elif tag == "TAG_SCRIPT_DATA_NUM_1":
            n1_val = safe_int_or_none(value)
            if n1_val is not None:
                ent["script_num_1"] = n1_val
        elif tag == "TAG_SCRIPT_DATA_NUM_2":
            n2_val = safe_int_or_none(value)
            if n2_val is not None:
                ent["script_num_2"] = n2_val
        elif tag == "ENCHANTMENT_INVISIBLE":
            ent["enchantment_invisible"] = safe_int(value, ent["enchantment_invisible"])
        elif tag == "CREATOR_DBID":
            ent["creator_dbf_id"] = safe_int(value, ent["creator_dbf_id"])
        elif tag == "MAGNETIC":
            ent["magnetic"] = safe_int(value, ent["magnetic"])
        elif tag == "MODULAR_ENTITY_PART_1":
            ent["modular_part_1"] = safe_int(value, ent["modular_part_1"])
        elif tag == "MODULAR_ENTITY_PART_2":
            ent["modular_part_2"] = safe_int(value, ent["modular_part_2"])
        elif tag == "PLAYER_ID":
            ent["player_id"] = value
        elif tag == "PLAYER_TECH_LEVEL":
            ent["tech_level"] = safe_int(value, ent["tech_level"])
        elif tag == "PLAYER_LEADERBOARD_PLACE":
            ent["place"] = safe_int(value, ent["place"])
        elif tag == "PLAYER_TRIPLES":
            ent["triples"] = safe_int(value, ent["triples"])
        elif tag == "BACON_FIRST_TRINKET_DATABASE_ID":
            ent["trinket1"] = safe_int(value, ent["trinket1"])
        elif tag == "BACON_SECOND_TRINKET_DATABASE_ID":
            ent["trinket2"] = safe_int(value, ent["trinket2"])
        elif tag == "TRANSIENT_ENTITY":
            ent["transient"] = safe_int(value, ent["transient"])
        elif tag == "BACON_LOCKED_MULLIGAN_HERO":
            ent["locked_hero"] = safe_int(value, ent["locked_hero"])
        elif tag == "IS_BACON_POOL_MINION":
            ent["is_pool_minion"] = safe_int(value, ent["is_pool_minion"])
        elif tag.startswith("BACON_SUBSET_"):
            sub = tag[len("BACON_SUBSET_"):]
            if value == "1":
                ent["subsets"].add(sub)
        elif tag == "ATTACHED":
            old_target = ent["attached"]
            if old_target and old_target != value:
                old_bucket = attached_by_target.get(old_target)
                if old_bucket is not None:
                    old_bucket.pop(ent["id"], None)
                    if not old_bucket:
                        attached_by_target.pop(old_target, None)
            ent["attached"] = value
            if value and value != "0":
                attached_by_target.setdefault(value, {})[ent["id"]] = None
                if ent["card_id"]:
                    dg = normalize_dark_gift_id(ent["card_id"])
                    if dg:
                        add_dark_gift(get_entity(value), dg)
        elif tag == "DARK_GIFT_ENTITY":
            if value and value != "0":
                dg_ent = entities.get(value)
                if dg_ent and dg_ent["card_id"]:
                    add_dark_gift(ent, dg_ent["card_id"])
        elif tag == "COPIED_FROM_ENTITY_ID":
            if value and value != "0":
                src = entities.get(value)
                if src:
                    for dg in src["dark_gifts"]:
                        add_dark_gift(ent, dg)

    def collect_dark_gifts_for_entity(ent):
        """エンティティ自身の継承済み恵み + 現在PLAY中で付与されている恵みエンチャントを集約する"""
        gifts = list(ent["dark_gifts"])
        target_eid = ent["id"]
        for other_eid in attached_by_target.get(target_eid, ()):
            other = entities.get(other_eid)
            if other and other["attached"] == target_eid and other["zone"] == "PLAY":
                dg = normalize_dark_gift_id(other["card_id"])
                if dg and dg not in gifts:
                    gifts.append(dg)
        return gifts

    def collect_enchantments_for_entity(ent):
        """エンティティに現在PLAY中で付与されている可視エンチャント一覧を収集する"""
        target_eid = ent["id"]
        enchs = []
        for other_eid in attached_by_target.get(target_eid, ()):
            other = entities.get(other_eid)
            if (
                not other
                or other["attached"] != target_eid
                or other["zone"] != "PLAY"
                or not other["card_id"]
                or other["enchantment_invisible"]
            ):
                continue
            if other["card_type"] and other["card_type"] != "ENCHANTMENT":
                continue
            item = {
                "card_id": other["card_id"],
                "name": other["name"],
                "n1": other["script_num_1"],
                "n2": other["script_num_2"],
                "creator_dbf_id": other["creator_dbf_id"],
                "magnetic": bool(other["magnetic"]),
            }
            if other["modular_part_1"] or other["modular_part_2"]:
                item["modular_parts"] = [other["modular_part_1"], other["modular_part_2"]]
            enchs.append((safe_int(other_eid), item))
        enchs.sort(key=lambda pair: pair[0])
        return [item for _, item in enchs]

    def get_turn_data(turn):
        return current_game["turns"].setdefault(
            turn,
            {
                "rolls": [],
                "dark_gifts": [],
                "discovers": [],
                "tier_start": 1,
                "tier_end": 1,
                "upgrade_cost_start": None,
                "gold_start": None,
                "max_gold_start": None,
                "gold_end": None,
                "max_gold_end": None,
                "hero_powers_end": [],
                "board_end": [],
                "hand_end": [],
                "opp_pid": None,
                "lb_tiers_start": {},
                "leaderboard": [],
                "my_hp_start": None,
                "my_hp_end_recruit": None,
                "combat": None,
                "end_recorded": False,
            },
        )

    def get_active_leaderboard_heroes():
        """ロビー全員（自分＋敵7人）の最新ヒーローエンティティ一覧を {pid: ent} で返す"""
        by_pid = {}
        for e in entities.values():
            if (
                e["zone"] == "SETASIDE"
                and e["card_type"] == "HERO"
                and e["controller"] == bob_pid
                and e["player_id"]
                and e["player_id"] != my_pid
                and e["place"] > 0
                and not e["transient"]
                and e["card_id"]
            ):
                prev = by_pid.get(e["player_id"])
                if prev is None or safe_int(e["id"]) > safe_int(prev["id"]):
                    by_pid[e["player_id"]] = e
        if my_hero_eid and my_hero_eid in entities and my_pid:
            mh = entities[my_hero_eid]
            if mh["card_id"]:
                by_pid[my_pid] = mh
        return by_pid

    def build_minion_snapshot(ent):
        return {
            "card_id": ent["card_id"],
            "atk": ent["atk"],
            "health": ent["health"],
            "golden": bool(ent["premium"] or ent["card_id"].endswith("_G")),
            "taunt": bool(ent["taunt"]),
            "divine_shield": bool(ent["divine_shield"]),
            "reborn": bool(ent["reborn"]),
            "poisonous": bool(ent["poisonous"]),
            "venomous": bool(ent["venomous"]),
            "windfury": bool(ent["windfury"]),
            "resilient": bool(ent["resilient"]),
            "dark_gifts": collect_dark_gifts_for_entity(ent),
            "enchantments": collect_enchantments_for_entity(ent),
        }

    def snap_replay_minion(ent):
        return {
            "id": ent["id"],
            "cid": ent["card_id"],
            "name": ent["name"],
            "atk": ent["atk"],
            "hp": ent["health"] - ent["damage"],
            "maxHp": ent["health"],
            "pos": ent["zone_pos"],
            "g": 1 if ent["premium"] else 0,
            "t": 1 if ent["taunt"] else 0,
            "ds": 1 if ent["divine_shield"] else 0,
            "rb": 1 if ent["reborn"] else 0,
            "p": 1 if ent["poisonous"] else 0,
            "vn": 1 if ent["venomous"] else 0,
            "wf": 1 if ent["windfury"] else 0,
            "st": 1 if ent["stealth"] else 0,
            "rs": 1 if ent["resilient"] else 0,
        }

    def snap_replay_boards():
        my_b = [
            e
            for e in entities.values()
            if e["controller"] == my_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "MINION"
            and e["card_id"]
        ]
        opp_b = [
            e
            for e in entities.values()
            if e["controller"] == bob_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "MINION"
            and e["card_id"]
        ]
        my_b.sort(key=lambda e: (e["zone_pos"], safe_int(e["id"])))
        opp_b.sort(key=lambda e: (e["zone_pos"], safe_int(e["id"])))
        return [snap_replay_minion(e) for e in my_b], [snap_replay_minion(e) for e in opp_b]

    def _replay_board_sig(board):
        return [
            (
                m["id"], m["cid"], m["atk"], m["hp"], m["maxHp"], m["pos"],
                m["g"], m["t"], m["ds"], m["rb"], m["p"], m["vn"], m["wf"], m["st"], m["rs"],
            )
            for m in board
        ]

    def opp_combat_hero_in_play():
        if not opp_combat_hero_eid:
            return False
        oh = entities.get(opp_combat_hero_eid)
        return bool(oh and oh["zone"] == "PLAY")

    def ensure_replay_start_snap(allow_without_opp_hero=False):
        nonlocal combat_replay_started, combat_replay_my_hero_snap, combat_replay_opp_hero_snap
        if combat_replay_started or not combat_replay_active:
            return
        oh = entities.get(opp_combat_hero_eid) if opp_combat_hero_eid else None
        if not oh:
            for e in entities.values():
                if (
                    e["controller"] == bob_pid
                    and e["zone"] == "PLAY"
                    and e["card_type"] == "HERO"
                    and e["card_id"]
                    and e["card_id"] != "TB_BaconShopBob"
                ):
                    oh = e
                    break
        if oh:
            combat_replay_opp_hero_snap = {
                "cid": oh["card_id"],
                "name": oh["name"],
                "hp": oh["health"] - oh["damage"],
                "armor": oh["armor"],
            }
        elif not allow_without_opp_hero:
            return
        mh = entities.get(my_hero_eid) if my_hero_eid else None
        if mh:
            combat_replay_my_hero_snap = {
                "cid": mh["card_id"],
                "name": mh["name"],
                "hp": mh["health"] - mh["damage"],
                "armor": mh["armor"],
            }
        my_b, opp_b = snap_replay_boards()
        combat_replay_steps.append({"kind": "start", "my": my_b, "opp": opp_b})
        combat_replay_started = True

    def settle_last_replay_attack():
        if combat_replay_frozen or not combat_replay_active or not combat_replay_steps:
            return
        last = combat_replay_steps[-1]
        if last["kind"] in ("attack", "effect_damage"):
            my_b, opp_b = snap_replay_boards()
            last["myAfter"] = my_b
            last["oppAfter"] = opp_b

    def build_combat_replay_data(result, dmg):
        nonlocal combat_replay_active, combat_replay_frozen
        if not combat_replay_active and not combat_replay_steps:
            return None
        ensure_replay_start_snap(allow_without_opp_hero=True)
        if combat_replay_steps and not combat_replay_frozen:
            settle_last_replay_attack()
        combat_replay_active = False
        combat_replay_frozen = True
        if not combat_replay_steps:
            return None
        for st in combat_replay_steps:
            if st["kind"] in ("attack", "effect_damage"):
                b_my = {m["id"]: m for m in st["myBefore"]}
                a_my = {m["id"]: m for m in st["myAfter"]}
                b_op = {m["id"]: m for m in st["oppBefore"]}
                a_op = {m["id"]: m for m in st["oppAfter"]}
                died = []
                summoned = []
                for mid, m in b_my.items():
                    if mid not in a_my:
                        died.append({"id": mid, "cid": m["cid"], "name": m["name"], "side": "ME"})
                for mid, m in b_op.items():
                    if mid not in a_op:
                        died.append({"id": mid, "cid": m["cid"], "name": m["name"], "side": "OPP"})
                for mid, m in a_my.items():
                    if mid not in b_my:
                        summoned.append({"id": mid, "cid": m["cid"], "name": m["name"], "side": "ME"})
                for mid, m in a_op.items():
                    if mid not in b_op:
                        summoned.append({"id": mid, "cid": m["cid"], "name": m["name"], "side": "OPP"})
                st["died"] = died
                st["summoned"] = summoned
        return {
            "result": result,
            "dmg": dmg,
            "myHero": combat_replay_my_hero_snap,
            "oppHero": combat_replay_opp_hero_snap,
            "steps": list(combat_replay_steps),
        }

    def snapshot_combat_start():
        """戦闘開始時点の相手盤面・相手ヒーロー・相手ヒーローパワーをスナップショットする"""
        nonlocal combat_snap_done, opp_combat_hero_eid, combat_opp_board_snap, combat_opp_hero_snap, combat_opp_hero_powers_snap
        opp_heroes = [
            e
            for e in entities.values()
            if e["controller"] == bob_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "HERO"
            and e["card_id"]
            and e["card_id"] != "TB_BaconShopBob"
        ]
        opp_board_ents = [
            e
            for e in entities.values()
            if e["controller"] == bob_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "MINION"
            and e["card_id"]
        ]
        opp_hp_ents = [
            e
            for e in entities.values()
            if e["controller"] == bob_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "HERO_POWER"
            and e["card_id"]
        ]
        opp_board_ents.sort(key=lambda e: e["zone_pos"])
        opp_hp_ents.sort(key=lambda e: (e["zone_pos"], safe_int(e["id"])))
        opp_combat_hero_eid = opp_heroes[0]["id"] if opp_heroes else None
        combat_opp_board_snap = [build_minion_snapshot(e) for e in opp_board_ents]
        combat_opp_hero_powers_snap = [
            {
                "card_id": e["card_id"],
                "name": e["name"],
                "cost": e["cost"],
            }
            for e in opp_hp_ents
        ]
        if opp_heroes:
            oh = opp_heroes[0]
            combat_opp_hero_snap = {
                "card_id": oh["card_id"],
                "name": oh["name"],
                "hp": oh["health"] - oh["damage"],
                "armor": oh["armor"],
                "is_ghost": oh["card_id"] == "TB_BaconShop_HERO_KelThuzad",
            }
        else:
            combat_opp_hero_snap = None
        combat_snap_done = True
        if combat_replay_active and opp_combat_hero_eid:
            ensure_replay_start_snap(allow_without_opp_hero=False)

    def finalize_combat_result():
        """戦闘終了時に勝敗・ダメージ・自残りライフ・相手盤面をターンへ記録する"""
        if not current_game or current_turn <= 0:
            return
        turn_data = get_turn_data(current_turn)
        if turn_data["combat"] is not None:
            return
        mh = entities.get(my_hero_eid) if my_hero_eid else None
        my_hp_after = (mh["health"] - mh["damage"], mh["armor"]) if mh else None

        # 対戦相手のリーダーボード情報を紐づけ
        opp_pid = turn_data["opp_pid"] or next_opp_pid
        opp_lb = None
        for entry in turn_data["leaderboard"]:
            if not entry["is_me"] and opp_pid and entry["pid"] == opp_pid:
                opp_lb = entry
                break
        if opp_lb is None and combat_opp_hero_snap:
            for entry in turn_data["leaderboard"]:
                if not entry["is_me"] and entry["card_id"] == combat_opp_hero_snap["card_id"]:
                    opp_lb = entry
                    break

        if combat_hero_attacker == "ME":
            result = "WIN"
        elif combat_hero_attacker == "OPP":
            result = "LOSS"
        else:
            result = "TIE"

        turn_data["combat"] = {
            "result": result,
            "damage": combat_dmg,
            "my_hp_before": combat_my_hp_before or turn_data["my_hp_end_recruit"],
            "my_hp_after": my_hp_after,
            "opp_board": list(combat_opp_board_snap),
            "opp_hero": opp_lb or combat_opp_hero_snap,
            "opp_hero_powers": list(combat_opp_hero_powers_snap),
            "opp_is_ghost": bool(combat_opp_hero_snap and combat_opp_hero_snap.get("is_ghost")),
            "replay": build_combat_replay_data(result, combat_dmg),
        }

    def current_tavern_buff():
        """現在の酒場バフ（全体・種族別・酒場呪文）のスナップショットを返す"""
        all_atk = 0
        all_hp = 0
        tribes = {}
        for se_eid in shop_buff_eids:
            se = entities.get(se_eid)
            if not se or se["controller"] != my_pid or se["zone"] != "PLAY":
                continue
            scid = se["card_id"]
            a = se["script_num_1"] or 0
            h = se["script_num_2"] or 0
            if a == 0 and h == 0:
                continue
            if scid == "BG_ShopBuff":
                all_atk += a
                all_hp += h
            else:
                tk = SHOP_BUFF_TRIBE_BY_CARD_ID.get(scid)
                if tk:
                    pa, ph = tribes.get(tk, (0, 0))
                    tribes[tk] = (pa + a, ph + h)
        return {
            "all": (all_atk, all_hp),
            "tribes": {k: v for k, v in sorted(tribes.items()) if v != (0, 0)},
            "spell": (tavern_spell_atk, tavern_spell_hp),
        }

    def create_roll(turn_data, carried_over):
        g = current_gold()
        mg = current_max_gold()
        if not turn_data["rolls"] and turn_data["gold_start"] is None:
            turn_data["gold_start"] = g
            turn_data["max_gold_start"] = mg
        tb = current_tavern_buff()
        roll = {
            "roll_index": len(turn_data["rolls"]),
            "offered": [],
            "carried_over": list(carried_over),
            "bought": [],
            "gold_start": g,
            "max_gold_start": mg,
            "gold_end": g,
            "max_gold_end": mg,
            "tavern_buff_start": tb,
            "tavern_buff_end": {
                "all": tb["all"],
                "tribes": dict(tb["tribes"]),
                "spell": tb["spell"],
            },
        }
        turn_data["rolls"].append(roll)
        return roll

    def ensure_current_roll():
        """現在のターンの最新リロール枠を取得（なければ作成）"""
        turn_data = get_turn_data(current_turn)
        if not turn_data["rolls"]:
            create_roll(turn_data, [])
        return turn_data["rolls"][-1]

    def update_current_roll_gold():
        """現在のロールの行動後所持金を更新する"""
        if not current_game or not is_recruit_phase or current_turn <= 0 or in_reroll_block:
            return
        turn_data = current_game["turns"].get(current_turn)
        if not turn_data or not turn_data["rolls"]:
            return
        roll = turn_data["rolls"][-1]
        roll["gold_end"] = current_gold()
        roll["max_gold_end"] = current_max_gold()

    def update_current_roll_tavern_buff():
        """現在のロールの行動後酒場バフを更新する"""
        if not current_game or not is_recruit_phase or current_turn <= 0 or in_reroll_block:
            return
        turn_data = current_game["turns"].get(current_turn)
        if not turn_data or not turn_data["rolls"]:
            return
        turn_data["rolls"][-1]["tavern_buff_end"] = current_tavern_buff()

    def snapshot_end_of_turn():
        """ターン終了時点の自分のヒーローパワー・盤面ミニオン・手札・残り所持金・リーダーボードを記録する"""
        nonlocal frozen_from_prev_turn, prev_lb_tiers_end
        if not current_game or current_turn <= 0:
            return
        turn_data = get_turn_data(current_turn)
        if turn_data["end_recorded"]:
            return

        # ターン終了時の自分のヒーローパワー（呪文等で変更されることがあるため毎ターン記録）
        hp_ents = [
            e
            for e in entities.values()
            if e["controller"] == my_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "HERO_POWER"
            and e["card_id"]
        ]
        hp_ents.sort(key=lambda e: (e["zone_pos"], safe_int(e["id"])))
        turn_data["hero_powers_end"] = [
            {
                "card_id": e["card_id"],
                "name": e["name"],
                "cost": e["cost"],
            }
            for e in hp_ents
        ]

        # 盤面ミニオン（左から順）
        board_ents = [
            e
            for e in entities.values()
            if e["controller"] == my_pid
            and e["zone"] == "PLAY"
            and e["card_type"] == "MINION"
            and e["card_id"]
        ]
        board_ents.sort(key=lambda e: e["zone_pos"])
        turn_data["board_end"] = [build_minion_snapshot(e) for e in board_ents]

        # 手札カード（左から順）
        hand_ents = [
            e
            for e in entities.values()
            if e["controller"] == my_pid and e["zone"] == "HAND" and e["card_id"]
        ]
        hand_ents.sort(key=lambda e: e["zone_pos"])
        turn_data["hand_end"] = [
            {
                "card_id": e["card_id"],
                "card_type": e["card_type"],
                "atk": e["atk"],
                "health": e["health"],
                "golden": bool(e["premium"] or e["card_id"].endswith("_G")),
                "dark_gifts": collect_dark_gifts_for_entity(e),
            }
            for e in hand_ents
        ]

        turn_data["gold_end"] = current_gold()
        turn_data["max_gold_end"] = current_max_gold()
        if turn_data["rolls"]:
            turn_data["rolls"][-1]["gold_end"] = turn_data["gold_end"]
            turn_data["rolls"][-1]["max_gold_end"] = turn_data["max_gold_end"]

        # 自分の残りライフ（雇用フェーズ終了時）
        if my_hero_eid and my_hero_eid in entities:
            mh = entities[my_hero_eid]
            turn_data["my_hp_end_recruit"] = (mh["health"] - mh["damage"], mh["armor"])

        # リーダーボード全員分（自分＋敵7人）のスナップショット
        opp_pid = next_opp_pid or turn_data["opp_pid"]
        turn_data["opp_pid"] = opp_pid
        lb_map = get_active_leaderboard_heroes()
        lb_entries = []
        new_prev_tiers = {}
        for pid, ent in lb_map.items():
            is_me = pid == my_pid
            t_end = turn_data["tier_end"] if is_me else ent["tech_level"]
            t_start = (
                turn_data["tier_start"]
                if is_me
                else turn_data["lb_tiers_start"].get(pid, prev_lb_tiers_end.get(pid, t_end))
            )
            new_prev_tiers[pid] = t_end
            lb_entries.append(
                {
                    "pid": pid,
                    "is_me": is_me,
                    "is_opponent": (not is_me) and (pid == opp_pid),
                    "card_id": ent["card_id"],
                    "name": ent["name"],
                    "place": ent["place"],
                    "tier_start": t_start,
                    "tier_end": t_end,
                    "hp": ent["health"] - ent["damage"],
                    "armor": ent["armor"],
                    "triples": ent["triples"],
                    "trinket1": ent["trinket1"],
                    "trinket2": ent["trinket2"],
                }
            )
        lb_entries.sort(key=lambda x: (x["place"] if x["place"] > 0 else 99, x["pid"]))
        turn_data["leaderboard"] = lb_entries
        if new_prev_tiers:
            prev_lb_tiers_end = new_prev_tiers

        # 凍結して次ターンに持ち越す酒場カードを記録
        frozen_from_prev_turn = [
            cid
            for eid, cid in active_tavern_eids.items()
            if eid in entities and entities[eid]["frozen"]
        ]
        active_tavern_eids.clear()
        turn_data["end_recorded"] = True

    def finalize_game_meta():
        """試合内で出現した単一種族プールミニオンから出現種族・BAN種族を確定する"""
        if not current_game:
            return
        active_set = set()
        for ent in entities.values():
            if ent["is_pool_minion"] == 1 and ent["entered_play"] and len(ent["subsets"]) == 1:
                sub = next(iter(ent["subsets"]))
                if sub in BG_TRIBE_LABELS:
                    active_set.add(sub)
        roster = list(BG_BASE_TRIBES)
        for extra in sorted(active_set):
            if extra not in roster:
                roster.append(extra)
        current_game["active_tribes"] = [t for t in roster if t in active_set]
        current_game["banned_tribes"] = [t for t in roster if t not in active_set]

    def finalize_current_game():
        """試合終了・中断時（次試合開始またはEOF）に未確定の雇用／戦闘フェーズと種族メタを確定する"""
        if not current_game or current_game["is_battlegrounds"] is False:
            return
        if is_recruit_phase and current_turn > 0:
            snapshot_end_of_turn()
        elif (not is_recruit_phase) and current_turn > 0:
            if not combat_snap_done:
                snapshot_combat_start()
            finalize_combat_result()
        finalize_game_meta()

    def evaluate_entity(eid):
        """エンティティの状態変化から『新規提示』『リロール発生』『購入』を判定する"""
        nonlocal need_new_roll, in_reroll_block

        # 雇用フェーズ以外はスキップ
        if not current_game or not is_recruit_phase or current_turn <= 0:
            return
        ent = entities.get(eid)
        if not ent or not ent["card_id"]:
            return

        # 1. 酒場に新しく並んだカード（ボブ所有 & PLAY & ミニオン/酒場呪文）
        if (
            ent["controller"] == bob_pid
            and ent["zone"] == "PLAY"
            and ent["card_type"] in ("MINION", "BATTLEGROUND_SPELL")
            and not ent["offered_recorded"]
        ):
            if need_new_roll:
                need_new_roll = False
                in_reroll_block = False
                turn_data = get_turn_data(current_turn)
                create_roll(turn_data, active_tavern_eids.values())

            current_roll = ensure_current_roll()
            # 初期提示時に前ターンから凍結継続したカードと一致すれば carried_over へ振り分け
            if current_roll["roll_index"] == 0 and ent["card_id"] in frozen_from_prev_turn:
                frozen_from_prev_turn.remove(ent["card_id"])
                current_roll["carried_over"].append(ent["card_id"])
            else:
                current_roll["offered"].append(ent["card_id"])

            ent["offered_recorded"] = True
            ent["was_in_tavern"] = True
            active_tavern_eids[eid] = ent["card_id"]
            return

        # 2. 酒場から購入したカード（以前酒場に存在し、自分所有 & HANDへ移動）
        if (
            ent["was_in_tavern"]
            and ent["controller"] == my_pid
            and ent["zone"] == "HAND"
            and not ent["bought_recorded"]
        ):
            active_tavern_eids.pop(eid, None)
            current_roll = ensure_current_roll()
            current_roll["bought"].append(ent["card_id"])
            ent["bought_recorded"] = True
            return

        # 3. リロール等で酒場から流されたカード（ボブ所有のままPLAY以外へ移動）
        if (
            eid in active_tavern_eids
            and ent["controller"] == bob_pid
            and ent["zone"] in ("REMOVEDFROMGAME", "GRAVEYARD", "SETASIDE")
        ):
            active_tavern_eids.pop(eid, None)
            need_new_roll = True

    with _LogLineRange(log_path, start_offset=start_offset, end_offset=end_offset) as f:
        for raw_line in f:
            # ゲーム種別・プレイヤー名の取得（DebugPrintGame行）
            if "GameState.DebugPrintGame() - " in raw_line and current_game:
                g_line = raw_line.split("GameState.DebugPrintGame() - ", 1)[1].strip()
                m_gtype = re_game_type.match(g_line)
                if m_gtype:
                    gtype = m_gtype.group(1)
                    current_game["game_type"] = gtype
                    current_game["is_battlegrounds"] = gtype.startswith("GT_BATTLEGROUNDS")
                    continue
                if current_game["is_battlegrounds"] is False:
                    continue
                m_pname = re_player_name.match(g_line)
                if m_pname and m_pname.group(1) == my_pid:
                    my_name = m_pname.group(2).strip()
                continue

            # 選択肢提示（開始時ヒーロー選択・悪夢の恵み・準備フェイズの発見全般）
            if "GameState.DebugPrintEntityChoices() - " in raw_line and current_game:
                if current_game["is_battlegrounds"] is False:
                    continue
                c_line = raw_line.split("GameState.DebugPrintEntityChoices() - ", 1)[1]
                if c_line.startswith("id="):
                    m_cid = re_choice_id.search(c_line)
                    choice_id = m_cid.group(1) if m_cid else ""
                    m_ctype = re.search(r"ChoiceType=(\S+)", c_line)
                    choice_type = m_ctype.group(1) if m_ctype else ""
                    turn_data = get_turn_data(current_turn) if current_turn > 0 else None
                    roll_idx = (
                        turn_data["rolls"][-1]["roll_index"]
                        if turn_data and turn_data["rolls"]
                        else 0
                    )
                    current_choice = {
                        "id": choice_id,
                        "choice_type": choice_type,
                        "source_cid": "",
                        "source_name": "",
                        "is_recruit": is_recruit_phase,
                        "turn": current_turn,
                        "roll_index": roll_idx,
                        "gold": current_gold(),
                        "max_gold": current_max_gold(),
                        "options": [],
                        "chosen_eid": None,
                        "chosen_eids": [],
                        "recorded": False,
                        "seq": 0,
                    }
                    if choice_id:
                        pending_choices[choice_id] = current_choice
                elif current_choice and "Source=" in c_line:
                    m_scid = re_ref_card_id.search(c_line)
                    if m_scid:
                        current_choice["source_cid"] = m_scid.group(1)
                    m_sname = re_entity_name.search(c_line)
                    if m_sname:
                        current_choice["source_name"] = m_sname.group(1)
                elif current_choice and "Entities[" in c_line:
                    m_eid = re_choice_id.search(c_line)
                    m_rcid = re_ref_card_id.search(c_line)
                    m_oname = re_entity_name.search(c_line)
                    if m_eid:
                        opt_eid = m_eid.group(1)
                        opt_ent = get_entity(opt_eid)
                        opt_cid = m_rcid.group(1) if m_rcid else opt_ent["card_id"]
                        opt_name = m_oname.group(1) if m_oname else opt_ent["name"]
                        if opt_name and not opt_ent["name"]:
                            opt_ent["name"] = opt_name
                        if opt_cid and not opt_ent["card_history"]:
                            record_card_id(opt_ent, opt_cid)
                        dg_list = collect_dark_gifts_for_entity(opt_ent)
                        current_choice["options"].append(
                            {
                                "eid": opt_eid,
                                "card_id": opt_cid,
                                "name": opt_name,
                                "card_type": opt_ent["card_type"],
                                "golden": bool(opt_ent["premium"] or opt_cid.endswith("_G")),
                                "dark_gifts": dg_list,
                            }
                        )
                continue

            # 選択結果（開始時ヒーロー選択・悪夢の恵み・準備フェイズの発見全般）
            if "GameState.DebugPrintEntitiesChosen() - " in raw_line and current_game:
                if current_game["is_battlegrounds"] is False:
                    continue
                ch_line = raw_line.split("GameState.DebugPrintEntitiesChosen() - ", 1)[1]
                if ch_line.startswith("id="):
                    m_cid = re_choice_id.search(ch_line)
                    current_chosen_id = m_cid.group(1) if m_cid else None
                elif "Entities[" in ch_line and current_chosen_id in pending_choices:
                    m_eid = re_choice_id.search(ch_line)
                    cb = pending_choices[current_chosen_id]
                    if m_eid and cb["choice_type"] == "MULLIGAN" and not current_game["hero_choices"]:
                        chosen_eid = m_eid.group(1)
                        hero_opts = []
                        for opt in cb["options"]:
                            oe = get_entity(opt["eid"])
                            hist = list(oe["card_history"]) if oe["card_history"] else [opt["card_id"]]
                            hero_opts.append(
                                {
                                    "eid": opt["eid"],
                                    "history": hist,
                                    "final_card_id": hist[-1],
                                    "locked": bool(oe["locked_hero"]),
                                    "chosen": opt["eid"] == chosen_eid,
                                }
                            )
                        current_game["hero_choices"] = hero_opts
                        pending_choices.pop(current_chosen_id, None)
                    elif m_eid and cb["source_cid"] == "BG36_MidGameEffect_010" and cb["turn"] > 0:
                        chosen_eid = m_eid.group(1)
                        if chosen_eid not in cb["chosen_eids"]:
                            cb["chosen_eids"].append(chosen_eid)
                        cb["chosen_eid"] = cb["chosen_eids"][0]
                        if not cb["recorded"]:
                            choice_seq += 1
                            cb["seq"] = choice_seq
                            cb["recorded"] = True
                            get_turn_data(cb["turn"])["dark_gifts"].append(cb)
                    elif (
                        m_eid
                        and cb["choice_type"] == "GENERAL"
                        and cb["is_recruit"]
                        and cb["turn"] > 0
                        and any(opt["card_id"] for opt in cb["options"])
                    ):
                        chosen_eid = m_eid.group(1)
                        if chosen_eid not in cb["chosen_eids"]:
                            cb["chosen_eids"].append(chosen_eid)
                        cb["chosen_eid"] = cb["chosen_eids"][0]
                        if not cb["recorded"]:
                            choice_seq += 1
                            cb["seq"] = choice_seq
                            cb["recorded"] = True
                            get_turn_data(cb["turn"])["discovers"].append(cb)
                continue

            if "GameState.DebugPrintPower() - " not in raw_line:
                continue
            line = raw_line.split("GameState.DebugPrintPower() - ", 1)[1].strip()

            if line.startswith("CREATE_GAME"):
                finalize_current_game()
                current_game = {
                    "turns": {},
                    "hero_card_id": "",
                    "hero_choices": [],
                    "active_tribes": [],
                    "banned_tribes": [],
                    "final_place": None,
                    "game_completed": False,
                    "state_complete": False,
                    "playstate": "",
                    "game_type": "",
                    "is_battlegrounds": None,
                    "has_bg_marker": False,
                }
                games.append(current_game)
                entities = {}
                attached_by_target = {}
                my_pid = None
                bob_pid = None
                my_name = None
                my_hero_eid = None
                is_recruit_phase = False
                current_turn = 0
                active_entity_id = None
                resources = 0
                resources_used = 0
                temp_resources = 0
                in_reroll_block = False
                shop_buff_eids = set()
                tavern_spell_atk = 0
                tavern_spell_hp = 0
                active_tavern_eids = {}
                frozen_from_prev_turn = []
                need_new_roll = False
                pending_choices = {}
                current_choice = None
                current_chosen_id = None
                choice_seq = 0
                in_my_player_block = False
                next_opp_pid = None
                prev_lb_tiers_end = {}
                combat_snap_done = False
                opp_combat_hero_eid = None
                combat_hero_attacker = None
                combat_dmg = 0
                combat_opp_board_snap = []
                combat_opp_hero_snap = None
                combat_opp_hero_powers_snap = []
                combat_my_hp_before = None
                board_visual_state = 1
                block_stack = []
                combat_replay_active = False
                combat_replay_frozen = False
                combat_replay_started = False
                combat_replay_steps = []
                combat_replay_attack_stack = []
                combat_replay_trigger_stack = []
                combat_replay_pending_dmg = None
                combat_replay_my_hero_snap = None
                combat_replay_opp_hero_snap = None
                continue

            if not current_game or current_game["is_battlegrounds"] is False:
                continue

            # エンティティの日本語名（ヒーロー名など）を自動記録
            if "[entityName=" in line:
                for m_en in re_entity_name.finditer(line):
                    e_name, e_id = m_en.groups()
                    if e_name:
                        get_entity(e_id)["name"] = e_name

            # GameType行が欠落した部分ログ用のバトルグラウンド判定フォールバック
            if not current_game["has_bg_marker"] and (
                "CardID=TB_BaconShopBob" in line
                or "CardID=TB_BaconShop_8P_PlayerE" in line
                or "tag=BACON_BARTENDER_CARD_ID " in line
                or "tag=TECH_LEVEL_MANA_GEM " in line
            ):
                current_game["has_bg_marker"] = True

            # 戦闘終了時の相手ヒーロー退場（盤面クリーンアップ開始）を検知してリプレイ盤面を確定
            if line.startswith("HIDE_ENTITY"):
                if combat_replay_active and not combat_replay_frozen:
                    m_hide = re_hide_entity.search(line)
                    if m_hide:
                        heid = m_hide.group(1) or m_hide.group(2)
                        if heid and opp_combat_hero_eid and heid == opp_combat_hero_eid:
                            settle_last_replay_attack()
                            combat_replay_frozen = True
                active_entity_id = None
                continue

            # ブロック開始の検知（リロールボタン・戦闘中攻撃/発動効果ブロック・リプレイ用ブロック階層追跡）
            if line.startswith("BLOCK_START"):
                if (
                    is_recruit_phase
                    and "BlockType=PLAY" in line
                    and "cardId=TB_BaconShop_8p_Reroll_Button" in line
                ):
                    update_current_roll_gold()
                    update_current_roll_tavern_buff()
                    in_reroll_block = True
                m_bs = re_block_start.search(line)
                btype = m_bs.group(1) if m_bs else "OTHER"
                beid = (m_bs.group(2) or m_bs.group(3)) if m_bs else None
                block_stack.append(btype)
                if (not is_recruit_phase) and current_turn > 0 and btype == "ATTACK":
                    if not combat_snap_done:
                        snapshot_combat_start()
                    if beid and beid.isdigit():
                        if my_hero_eid and beid == my_hero_eid:
                            combat_hero_attacker = "ME"
                        elif opp_combat_hero_eid and beid == opp_combat_hero_eid:
                            combat_hero_attacker = "OPP"
                    if combat_replay_active and not combat_replay_frozen:
                        ensure_replay_start_snap(allow_without_opp_hero=True)
                        settle_last_replay_attack()
                        my_b, opp_b = snap_replay_boards()
                        if len(combat_replay_steps) == 1 and combat_replay_steps[0]["kind"] == "start":
                            if (
                                _replay_board_sig(my_b) != _replay_board_sig(combat_replay_steps[0]["my"])
                                or _replay_board_sig(opp_b) != _replay_board_sig(combat_replay_steps[0]["opp"])
                            ):
                                combat_replay_steps.append({"kind": "soc", "my": my_b, "opp": opp_b})
                        combat_replay_attack_stack.append(
                            {
                                "block_depth": len(block_stack),
                                "init_eid": beid,
                                "attacker": None,
                                "defender": None,
                                "attacking_confirmed": None,
                                "defending_confirmed": None,
                                "my_before": my_b,
                                "opp_before": opp_b,
                                "damages": [],
                                "shield_pops": [],
                                "hero_predmg": 0,
                            }
                        )
                elif (
                    (not is_recruit_phase)
                    and current_turn > 0
                    and btype == "TRIGGER"
                    and combat_replay_active
                    and not combat_replay_frozen
                    and not combat_replay_attack_stack
                    and opp_combat_hero_in_play()
                    and board_visual_state == 2
                ):
                    ensure_replay_start_snap(allow_without_opp_hero=False)
                    if combat_replay_started:
                        m_tkw = re_trigger_kw.search(line)
                        tkw = m_tkw.group(1) if m_tkw else ""
                        my_b, opp_b = snap_replay_boards()
                        combat_replay_trigger_stack.append(
                            {
                                "block_depth": len(block_stack),
                                "init_eid": beid,
                                "trigger_kw": tkw,
                                "my_before": my_b,
                                "opp_before": opp_b,
                                "damages": [],
                                "tag_damages": {},
                                "predamages": {},
                                "shield_pops": [],
                                "child_steps": [],
                            }
                        )
                active_entity_id = None
                continue

            if line == "BLOCK_END":
                if block_stack:
                    cur_depth = len(block_stack)
                    btype = block_stack.pop()
                    if combat_replay_active and not combat_replay_frozen:
                        if combat_replay_attack_stack and combat_replay_attack_stack[-1]["block_depth"] == cur_depth:
                            atk = combat_replay_attack_stack.pop()
                            a_eid = atk["attacking_confirmed"] or atk["attacker"]
                            d_eid = atk["defending_confirmed"] or atk["defender"]
                            if a_eid and d_eid:
                                ae = entities.get(a_eid)
                                de = entities.get(d_eid)
                                if ae and de and ae["card_type"] == "HERO" and de["card_type"] == "HERO":
                                    side = "ME" if ae["controller"] == my_pid else "OPP"
                                    dmg_val = atk["hero_predmg"] or sum(
                                        x["dmg"] for x in atk["damages"] if x["eid"] == d_eid
                                    )
                                    combat_replay_steps.append(
                                        {
                                            "kind": "hero_attack",
                                            "side": side,
                                            "dmg": dmg_val,
                                            "my": atk["my_before"],
                                            "opp": atk["opp_before"],
                                        }
                                    )
                                    combat_replay_frozen = True
                                elif ae and de and ae["card_type"] == "MINION" and de["card_type"] == "MINION":
                                    side = "ME" if ae["controller"] == my_pid else "OPP"
                                    my_a, opp_a = snap_replay_boards()
                                    dmg_map = {}
                                    for d_ev in atk["damages"]:
                                        dmg_map[d_ev["eid"]] = dmg_map.get(d_ev["eid"], 0) + d_ev["dmg"]
                                    dmg_list = []
                                    for teid, dv in dmg_map.items():
                                        te = entities.get(teid)
                                        if te and te["card_type"] == "MINION":
                                            dmg_list.append(
                                                {
                                                    "id": teid,
                                                    "dmg": dv,
                                                    "side": "ME" if te["controller"] == my_pid else "OPP",
                                                }
                                            )
                                    b_all = {m["id"]: m for m in (atk["my_before"] + atk["opp_before"])}
                                    am = b_all.get(a_eid)
                                    dm = b_all.get(d_eid)
                                    combat_replay_steps.append(
                                        {
                                            "kind": "attack",
                                            "side": side,
                                            "attacker": a_eid,
                                            "defender": d_eid,
                                            "aCid": am["cid"] if am else ae["card_id"],
                                            "dCid": dm["cid"] if dm else de["card_id"],
                                            "aName": am["name"] if am else ae["name"],
                                            "dName": dm["name"] if dm else de["name"],
                                            "aStat": f"{am['atk']}/{am['hp']}" if am else "",
                                            "dStat": f"{dm['atk']}/{dm['hp']}" if dm else "",
                                            "damages": dmg_list,
                                            "shields": list(dict.fromkeys(atk["shield_pops"])),
                                            "myBefore": atk["my_before"],
                                            "oppBefore": atk["opp_before"],
                                            "myAfter": my_a,
                                            "oppAfter": opp_a,
                                        }
                                    )
                        elif combat_replay_trigger_stack and combat_replay_trigger_stack[-1]["block_depth"] == cur_depth:
                            trig = combat_replay_trigger_stack.pop()
                            raw_eid = trig["init_eid"]
                            raw_ent = entities.get(raw_eid) if (raw_eid and raw_eid.isdigit()) else None
                            src_ent = raw_ent
                            if (
                                raw_ent
                                and raw_ent["card_type"] == "ENCHANTMENT"
                                and raw_ent["attached"]
                                and raw_ent["attached"] != "0"
                            ):
                                att = entities.get(raw_ent["attached"])
                                if att:
                                    src_ent = att

                            tkw_up = (trig["trigger_kw"] or "").upper()
                            is_avenge = (
                                "AVENGE" in tkw_up
                                or tkw_up == "2129"
                                or bool(raw_ent and raw_ent.get("avenge"))
                                or bool(src_ent and src_ent.get("avenge"))
                            )
                            if is_avenge:
                                trigger_type = "avenge"
                            elif "DEATHRATTLE" in tkw_up:
                                trigger_type = "deathrattle"
                            elif "START_OF_COMBAT" in tkw_up:
                                trigger_type = "soc"
                            else:
                                trigger_type = "effect"

                            dmg_map = {}
                            dmg_order = []
                            for d_ev in trig["damages"]:
                                teid = d_ev["eid"]
                                if teid not in dmg_map:
                                    dmg_order.append(teid)
                                dmg_map[teid] = dmg_map.get(teid, 0) + d_ev["dmg"]
                            for teid, dv in trig["tag_damages"].items():
                                if teid not in dmg_map and dv > 0:
                                    dmg_order.append(teid)
                                    dmg_map[teid] = dv

                            dmg_list = []
                            for teid in dmg_order:
                                dv = dmg_map[teid]
                                te = entities.get(teid)
                                if dv > 0 and te and te["card_type"] == "MINION":
                                    dmg_list.append(
                                        {
                                            "id": teid,
                                            "dmg": dv,
                                            "side": "ME" if te["controller"] == my_pid else "OPP",
                                        }
                                    )

                            shield_list = []
                            for seid in dict.fromkeys(trig["shield_pops"]):
                                se = entities.get(seid)
                                if se and se["card_type"] == "MINION":
                                    if is_avenge or trig["predamages"].get(seid, 0) > 0 or dmg_list:
                                        shield_list.append(seid)

                            has_hit = bool(dmg_list or shield_list)
                            if has_hit and src_ent and src_ent["controller"] in (my_pid, bob_pid):
                                side = "ME" if src_ent["controller"] == my_pid else "OPP"
                                b_all = {m["id"]: m for m in (trig["my_before"] + trig["opp_before"])}
                                sm = b_all.get(src_ent["id"])
                                if trig["child_steps"]:
                                    my_a = trig["child_steps"][0]["myBefore"]
                                    opp_a = trig["child_steps"][0]["oppBefore"]
                                else:
                                    my_a, opp_a = snap_replay_boards()

                                dmg_by_id = {d["id"]: d["dmg"] for d in dmg_list}
                                shield_set = set(shield_list)
                                target_ids = list(dict.fromkeys([d["id"] for d in dmg_list] + shield_list))
                                targets = []
                                for tid in target_ids:
                                    te = entities.get(tid)
                                    tm = b_all.get(tid)
                                    targets.append(
                                        {
                                            "id": tid,
                                            "cid": tm["cid"] if tm else (te["card_id"] if te else ""),
                                            "name": tm["name"] if tm else (te["name"] if te else ""),
                                            "stat": f"{tm['atk']}/{tm['hp']}" if tm else "",
                                            "side": "ME" if (te and te["controller"] == my_pid) else "OPP",
                                            "dmg": dmg_by_id.get(tid, 0),
                                            "shield": tid in shield_set,
                                        }
                                    )

                                step_obj = {
                                    "kind": "effect_damage",
                                    "triggerType": trigger_type,
                                    "side": side,
                                    "source": src_ent["id"],
                                    "sCid": sm["cid"] if sm else src_ent["card_id"],
                                    "sName": sm["name"] if sm else src_ent["name"],
                                    "sStat": f"{sm['atk']}/{sm['hp']}" if sm else "",
                                    "targets": targets,
                                    "damages": dmg_list,
                                    "shields": shield_list,
                                    "myBefore": trig["my_before"],
                                    "oppBefore": trig["opp_before"],
                                    "myAfter": my_a,
                                    "oppAfter": opp_a,
                                }

                                if combat_replay_trigger_stack:
                                    combat_replay_trigger_stack[-1]["child_steps"].append(step_obj)
                                    combat_replay_trigger_stack[-1]["child_steps"].extend(trig["child_steps"])
                                else:
                                    if len(combat_replay_steps) == 1 and combat_replay_steps[0]["kind"] == "start":
                                        if (
                                            _replay_board_sig(trig["my_before"]) != _replay_board_sig(combat_replay_steps[0]["my"])
                                            or _replay_board_sig(trig["opp_before"]) != _replay_board_sig(combat_replay_steps[0]["opp"])
                                        ):
                                            combat_replay_steps.append(
                                                {"kind": "soc", "my": trig["my_before"], "opp": trig["opp_before"]}
                                            )
                                    elif combat_replay_steps and combat_replay_steps[-1]["kind"] in (
                                        "attack",
                                        "effect_damage",
                                    ):
                                        combat_replay_steps[-1]["myAfter"] = trig["my_before"]
                                        combat_replay_steps[-1]["oppAfter"] = trig["opp_before"]
                                    combat_replay_steps.append(step_obj)
                                    combat_replay_steps.extend(trig["child_steps"])
                            elif trig["child_steps"]:
                                if combat_replay_trigger_stack:
                                    combat_replay_trigger_stack[-1]["child_steps"].extend(trig["child_steps"])
                                else:
                                    first_child = trig["child_steps"][0]
                                    if len(combat_replay_steps) == 1 and combat_replay_steps[0]["kind"] == "start":
                                        if (
                                            _replay_board_sig(first_child["myBefore"]) != _replay_board_sig(combat_replay_steps[0]["my"])
                                            or _replay_board_sig(first_child["oppBefore"]) != _replay_board_sig(combat_replay_steps[0]["opp"])
                                        ):
                                            combat_replay_steps.append(
                                                {
                                                    "kind": "soc",
                                                    "my": first_child["myBefore"],
                                                    "opp": first_child["oppBefore"],
                                                }
                                            )
                                    elif combat_replay_steps and combat_replay_steps[-1]["kind"] in (
                                        "attack",
                                        "effect_damage",
                                    ):
                                        combat_replay_steps[-1]["myAfter"] = first_child["myBefore"]
                                        combat_replay_steps[-1]["oppAfter"] = first_child["oppBefore"]
                                    combat_replay_steps.extend(trig["child_steps"])
                        elif (
                            (btype == "DEATHS" or cur_depth == 1)
                            and not combat_replay_attack_stack
                            and not combat_replay_trigger_stack
                            and opp_combat_hero_in_play()
                            and board_visual_state == 2
                        ):
                            settle_last_replay_attack()
                active_entity_id = None
                continue

            m_meta = re_meta_data.search(line)
            if m_meta:
                mtype, mdata, mcnt = m_meta.group(1), safe_int(m_meta.group(2), 0), safe_int(m_meta.group(3), 0)
                combat_replay_pending_dmg = (
                    {"dmg": mdata, "rem": mcnt}
                    if (
                        combat_replay_active
                        and not combat_replay_frozen
                        and (combat_replay_attack_stack or combat_replay_trigger_stack)
                        and mtype == "DAMAGE"
                        and mdata > 0
                    )
                    else None
                )
                continue

            if combat_replay_pending_dmg is not None:
                m_mi = re_meta_info.search(line)
                if m_mi:
                    teid = m_mi.group(1) or m_mi.group(2)
                    if teid:
                        if combat_replay_attack_stack:
                            combat_replay_attack_stack[-1]["damages"].append(
                                {"eid": teid, "dmg": combat_replay_pending_dmg["dmg"]}
                            )
                        elif combat_replay_trigger_stack:
                            combat_replay_trigger_stack[-1]["damages"].append(
                                {"eid": teid, "dmg": combat_replay_pending_dmg["dmg"]}
                            )
                    combat_replay_pending_dmg["rem"] -= 1
                    if combat_replay_pending_dmg["rem"] <= 0:
                        combat_replay_pending_dmg = None
                    continue
                combat_replay_pending_dmg = None

            m_player = re_player.search(line)
            if m_player:
                active_entity_id = None
                _, pid, lo = m_player.groups()
                if lo != "0":
                    my_pid = pid
                    in_my_player_block = True
                else:
                    bob_pid = pid
                    in_my_player_block = False
                continue

            m_full = re_full_entity.search(line)
            if m_full:
                in_my_player_block = False
                eid, card_id = m_full.groups()
                active_entity_id = eid
                ent = get_entity(eid)
                if card_id:
                    record_card_id(ent, card_id)
                continue

            m_show = re_show_entity.search(line)
            if m_show:
                in_my_player_block = False
                eid = m_show.group(1) or m_show.group(2)
                card_id = m_show.group(3)
                active_entity_id = eid
                ent = get_entity(eid)
                if card_id:
                    record_card_id(ent, card_id)
                    if ent["attached"] and ent["attached"] != "0":
                        dg = normalize_dark_gift_id(card_id)
                        if dg:
                            add_dark_gift(get_entity(ent["attached"]), dg)
                    evaluate_entity(eid)
                continue

            m_change = re_change_entity.search(line)
            if m_change:
                in_my_player_block = False
                eid = m_change.group(1) or m_change.group(2)
                card_id = m_change.group(3)
                active_entity_id = eid
                ent = get_entity(eid)
                if card_id:
                    record_card_id(ent, card_id)
                continue

            m_tc = re_tag_change.search(line)
            if m_tc:
                in_my_player_block = False
                active_entity_id = None
                eid, entity_name, tag, value = m_tc.groups()
                if not eid and entity_name and entity_name.isdigit():
                    eid = entity_name

                # 盤面ビジュアル状態（2=戦闘中 / 1=酒場復帰）
                if entity_name == "GameEntity" and tag == "BOARD_VISUAL_STATE":
                    new_bvs = safe_int(value, board_visual_state)
                    if combat_replay_active and not combat_replay_frozen and board_visual_state == 2 and new_bvs == 1:
                        combat_replay_frozen = True
                    board_visual_state = new_bvs

                # 戦闘リプレイ用の攻撃者・防御者・ヒーロー打点追跡
                if combat_replay_active and not combat_replay_frozen and combat_replay_attack_stack:
                    top_atk = combat_replay_attack_stack[-1]
                    if entity_name == "GameEntity" and tag == "PROPOSED_ATTACKER" and value != "0":
                        top_atk["attacker"] = value
                    elif entity_name == "GameEntity" and tag == "PROPOSED_DEFENDER" and value != "0":
                        top_atk["defender"] = value
                    elif tag == "ATTACKING" and value == "1" and eid:
                        top_atk["attacking_confirmed"] = eid
                    elif tag == "DEFENDING" and value == "1" and eid:
                        top_atk["defending_confirmed"] = eid
                    elif tag == "PREDAMAGE" and eid:
                        dv = safe_int(value, 0)
                        if dv > 0 and eid in (my_hero_eid, opp_combat_hero_eid):
                            top_atk["hero_predmg"] = dv
                elif (
                    combat_replay_active
                    and not combat_replay_frozen
                    and combat_replay_trigger_stack
                    and tag == "PREDAMAGE"
                    and eid
                ):
                    dv = safe_int(value, 0)
                    if dv > 0:
                        pm = combat_replay_trigger_stack[-1]["predamages"]
                        pm[eid] = max(pm.get(eid, 0), dv)

                # 戦闘中のヒーロー攻撃ダメージ（PREDAMAGE）を正確に記録
                if (not is_recruit_phase) and current_turn > 0 and tag == "PREDAMAGE":
                    dmg_val = safe_int(value, 0)
                    if dmg_val > 0:
                        if combat_hero_attacker == "ME" and eid == opp_combat_hero_eid:
                            combat_dmg = dmg_val
                        elif combat_hero_attacker == "OPP" and eid == my_hero_eid:
                            combat_dmg = dmg_val

                # ゲーム終了時のスナップショット（雇用フェーズ中に降参した場合など）
                if entity_name == "GameEntity" and tag == "STATE" and value == "COMPLETE":
                    if is_recruit_phase and current_turn > 0:
                        snapshot_end_of_turn()
                    elif (not is_recruit_phase) and current_turn > 0:
                        if not combat_snap_done:
                            snapshot_combat_start()
                        finalize_combat_result()
                    current_game["game_completed"] = True
                    current_game["state_complete"] = True
                    is_recruit_phase = False
                    continue

                # 戦闘フェーズの盤面スナップショット & 終了処理
                if entity_name == "GameEntity" and tag == "STEP" and (not is_recruit_phase) and current_turn > 0:
                    if value in ("MAIN_START", "MAIN_ACTION") and not combat_snap_done:
                        snapshot_combat_start()
                        if not opp_combat_hero_eid and value == "MAIN_START":
                            combat_snap_done = False
                    if value == "MAIN_ACTION" and combat_replay_active and not combat_replay_started:
                        ensure_replay_start_snap(allow_without_opp_hero=True)
                    elif value == "MAIN_END":
                        if not combat_snap_done:
                            snapshot_combat_start()
                        finalize_combat_result()
                    continue

                # 雇用フェーズのアクション開始時点でロール枠・昇格コスト・ロビー開始グレードを確定
                if entity_name == "GameEntity" and tag == "STEP" and value == "MAIN_ACTION":
                    if is_recruit_phase and current_turn > 0:
                        turn_data = get_turn_data(current_turn)
                        if next_opp_pid:
                            turn_data["opp_pid"] = next_opp_pid
                        for pid, lb_ent in get_active_leaderboard_heroes().items():
                            turn_data["lb_tiers_start"].setdefault(pid, lb_ent["tech_level"])
                        if turn_data["my_hp_start"] is None and my_hero_eid and my_hero_eid in entities:
                            mh = entities[my_hero_eid]
                            turn_data["my_hp_start"] = (mh["health"] - mh["damage"], mh["armor"])
                        if turn_data["upgrade_cost_start"] is None:
                            for e in entities.values():
                                if (
                                    e["controller"] == my_pid
                                    and e["zone"] == "PLAY"
                                    and e["card_id"].startswith("TB_BaconShopTechUp")
                                    and e["card_id"].endswith("_Button")
                                    and e["cost"] is not None
                                ):
                                    turn_data["upgrade_cost_start"] = e["cost"]
                                    break
                        if not turn_data["rolls"] and (active_tavern_eids or frozen_from_prev_turn):
                            create_roll(turn_data, frozen_from_prev_turn)
                            frozen_from_prev_turn = []
                    continue

                # 自分のプレイヤー状態（雇用フェーズ切替・実ターン番号・所持金・グレード・ヒーロー・対戦相手）
                if my_name and entity_name == my_name:
                    if tag == "CURRENT_PLAYER":
                        if value == "1":
                            is_recruit_phase = True
                            need_new_roll = False
                            in_reroll_block = False
                            temp_resources = 0
                            combat_replay_active = False
                            combat_replay_frozen = False
                            combat_replay_attack_stack = []
                            combat_replay_trigger_stack = []
                            combat_replay_pending_dmg = None
                        else:
                            if is_recruit_phase and current_turn > 0:
                                snapshot_end_of_turn()
                            is_recruit_phase = False
                            in_reroll_block = False
                            combat_snap_done = False
                            opp_combat_hero_eid = None
                            combat_hero_attacker = None
                            combat_dmg = 0
                            combat_opp_board_snap = []
                            combat_opp_hero_snap = None
                            combat_opp_hero_powers_snap = []
                            mh = entities.get(my_hero_eid) if my_hero_eid else None
                            combat_my_hp_before = (mh["health"] - mh["damage"], mh["armor"]) if mh else None
                            combat_replay_active = current_turn > 0
                            combat_replay_frozen = False
                            combat_replay_started = False
                            combat_replay_steps = []
                            combat_replay_attack_stack = []
                            combat_replay_trigger_stack = []
                            combat_replay_pending_dmg = None
                            combat_replay_my_hero_snap = None
                            combat_replay_opp_hero_snap = None
                    elif tag == "TURN" and is_recruit_phase:
                        turn_val = safe_int_or_none(value)
                        if turn_val is not None:
                            current_turn = turn_val
                        if current_turn > 0:
                            turn_data = get_turn_data(current_turn)
                            if prev_lb_tiers_end:
                                turn_data["lb_tiers_start"] = dict(prev_lb_tiers_end)
                            if next_opp_pid:
                                turn_data["opp_pid"] = next_opp_pid
                            if current_turn - 1 in current_game["turns"]:
                                prev_tier = current_game["turns"][current_turn - 1]["tier_end"]
                                turn_data["tier_start"] = prev_tier
                                turn_data["tier_end"] = prev_tier
                    elif tag == "NEXT_OPPONENT_PLAYER_ID":
                        next_opp_pid = value
                        if is_recruit_phase and current_turn > 0:
                            get_turn_data(current_turn)["opp_pid"] = value
                    elif tag == "HERO_ENTITY":
                        my_hero_eid = value
                        hero_ent = entities.get(value)
                        if hero_ent and hero_ent["card_id"]:
                            current_game["hero_card_id"] = hero_ent["card_id"]
                    elif tag == "PLAYSTATE" and value in ("WON", "LOST"):
                        current_game["playstate"] = value
                        current_game["game_completed"] = True
                        if value == "WON":
                            current_game["final_place"] = 1
                    elif tag == "PLAYER_TECH_LEVEL" and is_recruit_phase and current_turn > 0:
                        tier_val = safe_int_or_none(value)
                        if tier_val is not None:
                            get_turn_data(current_turn)["tier_end"] = tier_val
                    elif tag == "RESOURCES":
                        resources = safe_int(value, resources)
                        if is_recruit_phase and current_turn > 0:
                            turn_data = get_turn_data(current_turn)
                            if not turn_data["rolls"]:
                                turn_data["gold_start"] = current_gold()
                                turn_data["max_gold_start"] = current_max_gold()
                            update_current_roll_gold()
                    elif tag == "RESOURCES_USED":
                        resources_used = safe_int(value, resources_used)
                        if is_recruit_phase and current_turn > 0:
                            turn_data = get_turn_data(current_turn)
                            if not turn_data["rolls"]:
                                turn_data["gold_start"] = current_gold()
                                turn_data["max_gold_start"] = current_max_gold()
                            update_current_roll_gold()
                    elif tag == "TEMP_RESOURCES":
                        temp_resources = safe_int(value, temp_resources)
                        update_current_roll_gold()
                    elif tag == "TAVERN_SPELL_ATTACK_INCREASE":
                        tavern_spell_atk = safe_int(value, tavern_spell_atk)
                        update_current_roll_tavern_buff()
                    elif tag == "TAVERN_SPELL_HEALTH_INCREASE":
                        tavern_spell_hp = safe_int(value, tavern_spell_hp)
                        update_current_roll_tavern_buff()
                    continue

                # 自分のヒーローエンティティの対戦相手ID・最終順位
                if eid and my_hero_eid and eid == my_hero_eid:
                    if tag == "NEXT_OPPONENT_PLAYER_ID":
                        next_opp_pid = value
                        if is_recruit_phase and current_turn > 0:
                            get_turn_data(current_turn)["opp_pid"] = value
                    elif tag == "PLAYER_LEADERBOARD_PLACE":
                        place_val = safe_int(value, 0)
                        if place_val > 0 and current_game["playstate"] != "WON":
                            current_game["final_place"] = place_val

                # 酒場グレードアップの検知（自分のヒーローエンティティ）
                if eid and tag == "PLAYER_TECH_LEVEL" and is_recruit_phase and current_turn > 0:
                    ent = get_entity(eid)
                    if ent["controller"] == my_pid and ent["zone"] == "PLAY":
                        tier_val = safe_int_or_none(value)
                        if tier_val is not None:
                            get_turn_data(current_turn)["tier_end"] = tier_val

                if eid:
                    ent = get_entity(eid)
                    if combat_replay_active and not combat_replay_frozen:
                        if opp_combat_hero_eid and eid == opp_combat_hero_eid and tag == "ZONE" and value != "PLAY":
                            settle_last_replay_attack()
                            combat_replay_frozen = True
                        elif ent["card_id"] == "TB_BaconShopBob" and tag == "ZONE" and value == "PLAY":
                            combat_replay_frozen = True
                    apply_entity_tag(ent, tag, value)
                    evaluate_entity(eid)
                    if eid in shop_buff_eids and tag in (
                        "TAG_SCRIPT_DATA_NUM_1",
                        "TAG_SCRIPT_DATA_NUM_2",
                        "ZONE",
                        "CONTROLLER",
                    ):
                        update_current_roll_tavern_buff()
                continue

            m_sub = re_sub_tag.match(line)
            if m_sub:
                tag, value = m_sub.groups()
                if in_my_player_block:
                    if tag == "NEXT_OPPONENT_PLAYER_ID":
                        next_opp_pid = value
                    elif tag == "TAVERN_SPELL_ATTACK_INCREASE":
                        tavern_spell_atk = safe_int(value, tavern_spell_atk)
                    elif tag == "TAVERN_SPELL_HEALTH_INCREASE":
                        tavern_spell_hp = safe_int(value, tavern_spell_hp)
                elif active_entity_id:
                    ent = get_entity(active_entity_id)
                    apply_entity_tag(ent, tag, value)
                    evaluate_entity(active_entity_id)
                    if active_entity_id in shop_buff_eids and tag in (
                        "TAG_SCRIPT_DATA_NUM_1",
                        "TAG_SCRIPT_DATA_NUM_2",
                        "ZONE",
                        "CONTROLLER",
                    ):
                        update_current_roll_tavern_buff()

    finalize_current_game()

    bg_games = [
        g
        for g in games
        if g["turns"]
        and (
            g["is_battlegrounds"] is True
            or (g["is_battlegrounds"] is None and g["has_bg_marker"])
        )
    ]
    return bg_games


MINION_BUFF_CSS = r"""
/* ===== Minion Buff Tooltip & Modal Panel ===== */
.card-item.has-buffs .stat-pill {
  cursor: help;
  padding: 2px 5px;
  border-radius: 12px;
  background: rgba(34, 43, 62, 0.72);
  border: 1px solid rgba(114, 152, 224, 0.42);
  align-items: center;
  transition: border-color 0.14s ease, background 0.14s ease, box-shadow 0.14s ease;
}
.card-item.has-buffs:hover .stat-pill {
  border-color: #8bb8ff;
  background: rgba(42, 56, 84, 0.92);
  box-shadow: 0 0 8px rgba(120, 172, 255, 0.32);
}
.buff-info-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #27344d;
  border: 1px solid #6b8fd4;
  color: #bcd6ff;
  font-size: 0.72em;
  font-weight: 800;
  font-style: italic;
  line-height: 1;
  flex-shrink: 0;
}
.buff-tooltip {
  position: fixed;
  z-index: 10050;
  display: none;
  pointer-events: none;
  min-width: 240px;
  max-width: min(370px, calc(100vw - 24px));
  background: rgba(19, 23, 33, 0.97);
  border: 1px solid #596b91;
  border-radius: 10px;
  padding: 10px 12px;
  color: #e6ecf8;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.72);
  backdrop-filter: blur(4px);
  font-size: 0.82rem;
  line-height: 1.4;
}
.buff-tooltip.open { display: block; }
.bt-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 6px;
  border-bottom: 1px solid #30394f;
}
.bt-title {
  font-weight: 700;
  font-size: 0.94em;
  color: #f4f7ff;
  word-break: break-word;
}
.bt-cur-stats {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-weight: 700;
  font-size: 0.88em;
  font-variant-numeric: tabular-nums;
}
.bt-cur-atk { background: #c58b10; color: #fff; padding: 1px 6px; border-radius: 8px; }
.bt-cur-hp { background: #b8292f; color: #fff; padding: 1px 6px; border-radius: 8px; }
.bt-base {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  font-size: 0.84em;
  color: #9fb0cc;
  font-variant-numeric: tabular-nums;
}
.bt-total-pill {
  background: #173025;
  border: 1px solid #3a8c5e;
  color: #7df2aa;
  border-radius: 999px;
  padding: 0 7px;
  font-weight: 700;
}
.bt-total-pill.neg {
  background: #361e24;
  border-color: #9e4552;
  color: #ff9eab;
}
.bt-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 8px;
}
.bt-row {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 4px 7px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.035);
  border-left: 3px solid #4c648f;
}
.bt-row.bt-kind-stat { border-left-color: #4cc980; }
.bt-row.bt-kind-magnetic { border-left-color: #38bdf8; }
.bt-row-main {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}
.bt-name-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px;
  min-width: 0;
}
.bt-name {
  font-weight: 600;
  color: #edf2fc;
  word-break: break-word;
}
.bt-src {
  font-size: 0.86em;
  color: #8fa1c2;
}
.bt-cnt {
  font-size: 0.8em;
  font-weight: 700;
  color: #ffd76a;
  background: rgba(212, 166, 74, 0.16);
  border: 1px solid rgba(212, 166, 74, 0.4);
  border-radius: 4px;
  padding: 0 4px;
}
.bt-mag-tag {
  font-size: 0.74em;
  font-weight: 700;
  color: #7ee3ff;
  background: rgba(56, 189, 248, 0.16);
  border: 1px solid rgba(56, 189, 248, 0.45);
  border-radius: 4px;
  padding: 0 4px;
}
.bt-val {
  font-weight: 700;
  color: #6ef5a3;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.bt-val.neg { color: #ff9eab; }
.bt-desc {
  font-size: 0.85em;
  color: #c2cde0;
  line-height: 1.35;
}
.bt-more {
  margin-top: 6px;
  font-size: 0.82em;
  color: #93a7cc;
  text-align: center;
}
.card-modal-extra .stat-pill-buffed {
  cursor: default;
  background: transparent;
  border: none;
  padding: 0;
}
.card-modal-extra .buff-info-dot { display: none; }
.bt-modal-panel {
  width: 100%;
  box-sizing: border-box;
  margin-top: 4px;
  background: #171b26;
  border: 1px solid #3c4761;
  border-radius: 8px;
  padding: 9px 11px;
  text-align: left;
  font-size: 0.82rem;
  max-height: 34vh;
  overflow-y: auto;
}
.bt-modal-title {
  font-size: 0.86em;
  font-weight: 700;
  color: #9ec0ff;
  margin-bottom: 4px;
}
"""

MINION_BUFF_JS = r"""
(function() {
  const dataEl = document.getElementById('minion-buffs');
  const i18nEl = document.getElementById('minion-buff-i18n');
  const tip = document.getElementById('buff-tooltip');
  if (!dataEl || !tip) return;
  let BUFFS = {};
  let BI = {};
  try { BUFFS = JSON.parse(dataEl.textContent || '{}'); } catch (e) { return; }
  try { BI = JSON.parse((i18nEl && i18nEl.textContent) || '{}'); } catch (e) { BI = {}; }

  const esc = s => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  function fmtDelta(a, h) {
    return (a >= 0 ? '+' : '') + a + '/' + (h >= 0 ? '+' : '') + h;
  }

  function renderRowsHtml(rows, maxRows) {
    const shown = maxRows > 0 ? rows.slice(0, maxRows) : rows;
    const html = shown.map(r => {
      const kindCls = r.k === 'stat' ? 'bt-kind-stat' : (r.k === 'magnetic' ? 'bt-kind-magnetic' : '');
      const magBadge = r.k === 'magnetic' ? `<span class='bt-mag-tag'>${esc(BI.magnetic || 'Magnetic')}</span>` : '';
      const srcHtml = r.s ? `<span class='bt-src'>(${esc(r.s)})</span>` : '';
      const cntHtml = (r.c && r.c > 1) ? `<span class='bt-cnt'>×${esc(r.c)}</span>` : '';
      const negCls = (r.v && r.v.indexOf('-') !== -1) ? ' neg' : '';
      const valHtml = r.v ? `<span class='bt-val${negCls}'>${esc(r.v)}</span>` : '';
      const descHtml = r.t ? `<div class='bt-desc'>${esc(r.t)}</div>` : '';
      return `<div class='bt-row ${kindCls}'><div class='bt-row-main'><span class='bt-name-wrap'>${magBadge}<span class='bt-name'>${esc(r.n)}</span>${srcHtml}${cntHtml}</span>${valHtml}</div>${descHtml}</div>`;
    }).join('');
    const rem = maxRows > 0 ? (rows.length - shown.length) : 0;
    const moreHtml = rem > 0 ? `<div class='bt-more'>${esc((BI.more || '+{n} more').replace('{n}', rem))}</div>` : '';
    return `<div class='bt-list'>${html}</div>${moreHtml}`;
  }

  function renderBaseHtml(d) {
    if (d.baseAtk == null || d.baseHp == null) return '';
    const da = d.atk - d.baseAtk;
    const dh = d.hp - d.baseHp;
    const baseStr = (BI.base || 'Base {atk}/{hp}').replace('{atk}', d.baseAtk).replace('{hp}', d.baseHp);
    let totalHtml = '';
    if (da !== 0 || dh !== 0) {
      const totalStr = (BI.total || 'Total {delta}').replace('{delta}', fmtDelta(da, dh));
      const negCls = (da < 0 || dh < 0) ? ' neg' : '';
      totalHtml = `<span class='bt-total-pill${negCls}'>${esc(totalStr)}</span>`;
    }
    return `<div class='bt-base'><span>${esc(baseStr)}</span>${totalHtml}</div>`;
  }

  function renderTooltipHtml(d) {
    return (
      `<div class='bt-head'>` +
      `<span class='bt-title'>${esc(d.name)}</span>` +
      `<span class='bt-cur-stats'><span class='bt-cur-atk'>${esc(d.atk)}</span><span class='bt-cur-hp'>${esc(d.hp)}</span></span>` +
      `</div>` +
      renderBaseHtml(d) +
      renderRowsHtml(d.rows || [], 14)
    );
  }

  function positionTooltip(clientX, clientY) {
    const pad = 12;
    const offset = 16;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const rect = tip.getBoundingClientRect();
    let x = clientX + offset;
    let y = clientY + offset;
    if (x + rect.width + pad > vw) {
      x = clientX - rect.width - offset;
    }
    if (x < pad) x = pad;
    if (y + rect.height + pad > vh) {
      y = clientY - rect.height - offset;
    }
    if (y < pad) y = pad;
    tip.style.left = Math.round(x) + 'px';
    tip.style.top = Math.round(y) + 'px';
  }

  let activeCard = null;
  function showForCard(card, clientX, clientY) {
    const bid = card.dataset.buffId;
    const d = BUFFS[bid];
    if (!d) return;
    if (activeCard !== card) {
      activeCard = card;
      tip.innerHTML = renderTooltipHtml(d);
    }
    tip.classList.add('open');
    tip.setAttribute('aria-hidden', 'false');
    positionTooltip(clientX, clientY);
  }

  function hideTooltip() {
    activeCard = null;
    tip.classList.remove('open');
    tip.setAttribute('aria-hidden', 'true');
  }

  document.addEventListener('mouseover', function(e) {
    const card = e.target.closest('.card-item[data-buff-id]');
    if (!card) {
      if (activeCard) hideTooltip();
      return;
    }
    const modal = document.getElementById('card-modal');
    if (modal && modal.classList.contains('open')) return;
    showForCard(card, e.clientX, e.clientY);
  });

  document.addEventListener('mousemove', function(e) {
    if (!activeCard) return;
    const card = e.target.closest('.card-item[data-buff-id]');
    if (!card) {
      hideTooltip();
      return;
    }
    positionTooltip(e.clientX, e.clientY);
  });

  document.addEventListener('mouseout', function(e) {
    if (!activeCard) return;
    const rel = e.relatedTarget;
    if (!rel || !activeCard.contains(rel)) {
      hideTooltip();
    }
  });

  document.addEventListener('scroll', hideTooltip, true);
  window.hideMinionBuffTooltip = hideTooltip;
  window.renderMinionBuffModalPanel = function(buffId) {
    const d = BUFFS[buffId];
    if (!d || !d.rows || !d.rows.length) return null;
    const wrap = document.createElement('div');
    wrap.className = 'bt-modal-panel';
    const secTitle = (BI.section || 'Buffs ({n})').replace('{n}', d.rows.length);
    wrap.innerHTML = `<div class='bt-modal-title'>${esc(secTitle)}</div>` + renderBaseHtml(d) + renderRowsHtml(d.rows, 0);
    return wrap;
  };
})();
"""

COMBAT_REPLAY_CSS = r"""
/* ===== Combat Replay Styles ===== */
.replay-open-btn {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 4px 11px; border-radius: 999px;
  border: 1px solid #d4a64a;
  background: linear-gradient(135deg, #3b2d14, #594119);
  color: #ffe39b; font-size: 0.78rem; font-weight: 700; cursor: pointer;
  transition: transform 0.12s ease, box-shadow 0.15s ease, background 0.15s ease;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
}
.replay-open-btn:hover {
  background: linear-gradient(135deg, #523d18, #785820);
  box-shadow: 0 0 12px rgba(240, 192, 64, 0.45);
  transform: translateY(-1px);
}
.replay-modal {
  display: none; position: fixed; inset: 0; z-index: 2000;
  background: rgba(8, 10, 16, 0.86); backdrop-filter: blur(5px);
  padding: 14px; box-sizing: border-box; align-items: center; justify-content: center;
}
.replay-modal.open { display: flex; }
.replay-dialog {
  width: min(1320px, 98vw); height: min(900px, 95vh);
  background: #171a23; border: 1px solid #3c4356; border-radius: 14px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.7);
  display: flex; flex-direction: column; overflow: hidden; color: #f0f2f8;
}
.replay-topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 16px; background: #1f2431; border-bottom: 1px solid #32384a; flex-wrap: wrap;
}
.replay-title-group { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.replay-turn-nav { display: inline-flex; align-items: center; gap: 4px; }
.replay-nav-btn, .replay-close-btn {
  background: #2b3142; color: #e6ebf5; border: 1px solid #414a63;
  border-radius: 6px; padding: 4px 10px; font-size: 0.8rem; cursor: pointer;
}
.replay-nav-btn:hover:not(:disabled), .replay-close-btn:hover { background: #3a4259; border-color: #667399; }
.replay-nav-btn:disabled { opacity: 0.4; cursor: default; }
.replay-close-btn { font-size: 1rem; padding: 3px 10px; font-weight: 700; }
.replay-turn-label { font-size: 1rem; font-weight: 700; color: #ffd97d; min-width: 110px; text-align: center; }
.replay-body { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) 320px; }
@media (max-width: 980px) { .replay-body { grid-template-columns: 1fr; grid-template-rows: minmax(0, 1fr) 210px; } }
.replay-stage-col {
  display: flex; flex-direction: column; min-width: 0; min-height: 0;
  background: radial-gradient(ellipse at center, #262b3b 0%, #161922 78%); position: relative;
}
.replay-arena {
  flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: space-between;
  padding: 10px 14px; position: relative; overflow: hidden; user-select: none;
}
.replay-svg-layer { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 30; }
.replay-hero-strip {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 6px 12px; border-radius: 10px; background: rgba(18, 21, 30, 0.72);
  border: 1px solid #32384c; position: relative; z-index: 5;
}
.replay-hero-strip.hero-hit {
  border-color: #ff5c5c; box-shadow: 0 0 18px rgba(255, 76, 76, 0.55); animation: replay-shake 0.42s ease;
}
.replay-hero-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.replay-hero-avatar {
  width: 38px; height: 38px; border-radius: 50%; object-fit: cover; object-position: center 22%;
  border: 2px solid #8a7342; background: #232836; flex-shrink: 0;
}
.replay-hero-meta { display: flex; flex-direction: column; min-width: 0; }
.replay-hero-role { font-size: 0.68rem; color: #9ba5bd; letter-spacing: 0.04em; }
.replay-hero-name { font-size: 0.9rem; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.replay-hero-hp { display: flex; align-items: center; gap: 6px; font-size: 0.92rem; font-weight: 700; }
.replay-hero-dmg-burst {
  display: inline-block; padding: 2px 9px; border-radius: 999px; background: #d93025; color: #fff;
  font-size: 0.9rem; font-weight: 800; box-shadow: 0 0 12px rgba(255, 64, 64, 0.7); animation: replay-pop 0.35s ease;
}
.replay-board-row {
  display: flex; align-items: center; justify-content: center; gap: 10px;
  min-height: 184px; padding: 10px 4px; position: relative; z-index: 10; flex-wrap: nowrap;
}
.replay-board-empty {
  color: #7d879f; font-size: 0.86rem; font-style: italic;
  padding: 18px 24px; border: 1px dashed #373f54; border-radius: 10px;
}
.replay-center-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 6px 12px; background: rgba(16, 19, 27, 0.78);
  border: 1px solid #353c50; border-radius: 10px; z-index: 15; min-height: 34px;
}
.replay-action-text { font-size: 0.85rem; font-weight: 600; color: #edf1fa; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.replay-phase-tools { display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; }
.replay-mini-btn {
  background: #293044; color: #d8e1f5; border: 1px solid #444f6e;
  border-radius: 6px; padding: 3px 8px; font-size: 0.73rem; cursor: pointer;
}
.replay-mini-btn:hover { background: #37415c; }
.replay-mini-btn.active { background: #4d3c1b; border-color: #d4a64a; color: #ffe39b; }

/* ===== Minion Cards & High-Visibility Keyword Effects ===== */
.rcard {
  width: 118px; flex: 0 1 118px; min-width: 86px;
  background: #202431; border: 2px solid #41495f;
  border-radius: 11px; padding: 5px 5px 6px; box-sizing: border-box; position: relative;
  display: flex; flex-direction: column; align-items: center;
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s ease, border-color 0.2s ease, opacity 0.25s ease;
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.45);
}
.rcard.golden {
  border-color: #e4b44a;
  background: linear-gradient(180deg, #382d16 0%, #221d14 100%);
  box-shadow: 0 0 12px rgba(228, 180, 74, 0.38);
}

/* 挑発 (Taunt): Bold metallic silver shield frame + shield crest at top */
.rcard.has-taunt {
  border: 3px solid #cbd5e1;
  border-radius: 14px 14px 18px 18px;
  box-shadow: 0 0 0 2px #475569, 0 6px 14px rgba(0, 0, 0, 0.55);
}
.rcard.has-taunt.golden {
  border-color: #f3d27a;
  box-shadow: 0 0 0 2px #8a6a1f, 0 0 14px rgba(243, 210, 122, 0.45);
}
.rcard-taunt-crest {
  position: absolute;
  top: -11px;
  left: 50%;
  transform: translateX(-50%);
  background: linear-gradient(180deg, #e2e8f0 0%, #94a3b8 100%);
  color: #111827;
  border: 1.5px solid #334155;
  border-radius: 999px;
  padding: 1px 8px;
  font-size: 0.65rem;
  font-weight: 900;
  line-height: 1.3;
  white-space: nowrap;
  z-index: 12;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.65);
  letter-spacing: 0.02em;
}

/* 蘇り (Reborn): Iconic bright cyan-blue glow aura */
.rcard.has-reborn {
  box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.85), 0 0 16px rgba(14, 165, 233, 0.65);
}
.rcard.has-taunt.has-reborn {
  box-shadow: 0 0 0 2px #475569, 0 0 0 4px rgba(56, 189, 248, 0.85), 0 0 18px rgba(14, 165, 233, 0.7);
}
.rcard.has-reborn::before {
  content: "";
  position: absolute;
  inset: -4px;
  border-radius: inherit;
  border: 2px dashed rgba(125, 211, 252, 0.82);
  pointer-events: none;
  z-index: 1;
}

/* 聖なる盾 (Divine Shield): Golden luminous bubble over art + outer yellow halo */
.rcard.has-ds::after {
  content: "";
  position: absolute;
  inset: -6px;
  border-radius: 16px;
  border: 2.5px solid rgba(255, 224, 90, 0.92);
  box-shadow: 0 0 16px rgba(255, 212, 59, 0.58), inset 0 0 12px rgba(255, 224, 90, 0.25);
  pointer-events: none;
  z-index: 6;
}
.rcard.has-ds .rcard-art-wrap::after {
  content: "";
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at 32% 28%, rgba(255, 248, 196, 0.34) 0%, rgba(255, 208, 48, 0.14) 55%, rgba(255, 196, 0, 0.28) 100%);
  box-shadow: inset 0 0 12px rgba(255, 224, 90, 0.65);
  pointer-events: none;
  z-index: 2;
}

/* 隠れ身 (Stealth): Smoky dim art */
.rcard.has-stealth .rcard-art {
  filter: brightness(0.62) saturate(0.75);
}

/* 強靭 (Resilient): Warm bronze armor border accent */
.rcard.has-resilient:not(.golden):not(.has-taunt) {
  border-color: #d97706;
  box-shadow: 0 0 10px rgba(217, 119, 6, 0.32);
}

/* Combat action highlights (override border/glow while active) */
.rcard.is-attacker {
  border-color: #4ec3ff !important;
  box-shadow: 0 0 22px rgba(78, 195, 255, 0.9) !important;
  z-index: 25;
}
.rcard.is-defender {
  border-color: #ff5f5f !important;
  box-shadow: 0 0 22px rgba(255, 95, 95, 0.9) !important;
  z-index: 22;
}
.rcard.is-cleaved {
  border-color: #ff9a42 !important;
  box-shadow: 0 0 16px rgba(255, 154, 66, 0.78) !important;
  z-index: 21;
}
.rcard.is-avenge-src {
  border-color: #fbbf24 !important;
  box-shadow: 0 0 24px rgba(251, 191, 36, 0.95), 0 0 42px rgba(249, 115, 22, 0.58) !important;
  z-index: 26;
  animation: replay-avenge-pulse 0.45s ease;
}
.rcard.is-effect-src {
  border-color: #c084fc !important;
  box-shadow: 0 0 22px rgba(192, 132, 252, 0.9), 0 0 36px rgba(139, 92, 246, 0.5) !important;
  z-index: 26;
  animation: replay-avenge-pulse 0.45s ease;
}
.rcard.is-effect-target {
  border-color: #ff7043 !important;
  box-shadow: 0 0 22px rgba(255, 92, 56, 0.92) !important;
  z-index: 23;
}
.rcard.is-hit { animation: replay-shake 0.36s ease; }
.rcard.is-dying { opacity: 0.45; filter: grayscale(0.55); }
.rcard.is-summoned {
  border-color: #5ee6a8 !important;
  box-shadow: 0 0 18px rgba(94, 230, 168, 0.72) !important;
  animation: replay-pop 0.35s ease;
}
.rcard.is-buffed {
  box-shadow: 0 0 16px rgba(121, 232, 121, 0.62);
}

.rcard-art-wrap {
  width: 100%;
  height: 76px;
  border-radius: 7px;
  overflow: hidden;
  background: #141720;
  position: relative;
}
.rcard-art { width: 100%; height: 100%; object-fit: cover; object-position: center 22%; display: block; }
.rcard-name {
  margin-top: 4px; font-size: 0.69rem; font-weight: 600; line-height: 1.2; text-align: center;
  color: #e8edf8; width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

/* Dedicated clear Japanese keyword badges row (always legible!) */
.rcard-kw-bar {
  width: 100%;
  min-height: 18px;
  margin-top: 3px;
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  gap: 3px;
}
.rkw-pill {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 0.63rem;
  font-weight: 800;
  line-height: 1.25;
  white-space: nowrap;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.45);
}
.rkw-taunt  { background: #cbd5e1; color: #0f172a; border: 1px solid #f8fafc; }
.rkw-ds     { background: #facc15; color: #1a1c23; border: 1px solid #fef08a; }
.rkw-reborn { background: #0ea5e9; color: #ffffff; border: 1px solid #7dd3fc; }
.rkw-poison { background: #16a34a; color: #ffffff; border: 1px solid #86efac; }
.rkw-venom  { background: #65a30d; color: #ffffff; border: 1px solid #bef264; }
.rkw-wf     { background: #0d9488; color: #ffffff; border: 1px solid #5eead4; }
.rkw-stealth{ background: #4f46e5; color: #ffffff; border: 1px solid #a5b4fc; }
.rkw-resilient{ background: #c2410c; color: #ffffff; border: 1px solid #fdba74; }
.rkw-new    { animation: replay-pop 0.4s ease; box-shadow: 0 0 10px rgba(255, 255, 255, 0.85); }

.rcard-stats {
  width: 100%; display: flex; justify-content: space-between; align-items: center;
  margin-top: 4px; padding: 0 2px; box-sizing: border-box; font-weight: 800; font-size: 0.82rem;
}
.rcard-atk { background: #7c5612; border: 1px solid #d4a64a; color: #fff6d6; padding: 1px 6px; border-radius: 999px; min-width: 24px; text-align: center; }
.rcard-hp { background: #7b1e24; border: 1px solid #e06169; color: #fff; padding: 1px 6px; border-radius: 999px; min-width: 24px; text-align: center; }
.rcard-hp.damaged { background: #a51c1c; color: #ffd3d3; }
.rcard-stat-up { box-shadow: 0 0 8px rgba(105, 240, 120, 0.85); border-color: #69f078 !important; color: #c8ffd0 !important; }
.rcard-float {
  position: absolute; top: 24%; left: 50%; transform: translate(-50%, -50%);
  padding: 3px 9px; border-radius: 999px; font-size: 0.9rem; font-weight: 900;
  white-space: nowrap; z-index: 40; pointer-events: none;
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.65); animation: replay-float 0.55s ease forwards;
}
.rcard-float.dmg { background: #d92d20; color: #fff; border: 2px solid #ffb4ad; }
.rcard-float.shield { background: #c89614; color: #fffbe6; border: 2px solid #fff0a8; top: 52%; font-size: 0.75rem; }
.rcard-float.summon { background: #147a56; color: #e6fff5; border: 1px solid #76f2c4; top: 14%; font-size: 0.72rem; }
.rcard-float.kwgain { background: #0284c7; color: #f0f9ff; border: 1.5px solid #bae6fd; top: 38%; font-size: 0.73rem; }
.rcard-float.dead { background: #232630; color: #ffb8b8; border: 1px solid #ff6b6b; top: 62%; font-size: 0.75rem; }
.rcard-float.avenge { background: linear-gradient(135deg, #b45309, #ea580c); color: #fff7ed; border: 2px solid #fde047; top: 14%; font-size: 0.74rem; box-shadow: 0 0 14px rgba(251, 191, 36, 0.85); }
.rcard-float.effect { background: linear-gradient(135deg, #6d28d9, #9333ea); color: #faf5ff; border: 2px solid #e9d5ff; top: 14%; font-size: 0.74rem; box-shadow: 0 0 12px rgba(192, 132, 252, 0.8); }

.replay-controls {
  display: flex; align-items: center; gap: 10px; padding: 9px 14px;
  background: #1b202c; border-top: 1px solid #31384a; flex-wrap: wrap;
}
.replay-btn-group { display: inline-flex; align-items: center; gap: 5px; }
.replay-ctrl-btn {
  background: #283044; color: #f0f3fa; border: 1px solid #424d69;
  border-radius: 7px; padding: 5px 10px; font-size: 0.84rem; font-weight: 600; cursor: pointer;
}
.replay-ctrl-btn:hover:not(:disabled) { background: #36415c; border-color: #6b7ba6; }
.replay-ctrl-btn:disabled { opacity: 0.4; cursor: default; }
.replay-ctrl-btn.primary { background: linear-gradient(135deg, #2b6cb0, #3b82f6); border-color: #60a5fa; min-width: 82px; }
.replay-ctrl-btn.primary:hover { background: linear-gradient(135deg, #357dc9, #4d91ff); }
.replay-scrubber-wrap { flex: 1; min-width: 140px; display: flex; align-items: center; gap: 8px; }
.replay-scrubber { flex: 1; accent-color: #f0c040; cursor: pointer; }
.replay-step-counter { font-size: 0.78rem; color: #b7c2da; min-width: 72px; text-align: right; font-variant-numeric: tabular-nums; }
.replay-speed-group { display: inline-flex; gap: 3px; }
.replay-speed-btn { background: #232938; color: #aab5cc; border: 1px solid #394259; border-radius: 5px; padding: 4px 7px; font-size: 0.74rem; cursor: pointer; }
.replay-speed-btn.active { background: #4e3d1a; color: #ffe39b; border-color: #d4a64a; font-weight: 700; }

.replay-log-col { border-left: 1px solid #303749; background: #141720; display: flex; flex-direction: column; min-height: 0; }
.replay-log-head {
  padding: 9px 12px; font-size: 0.8rem; font-weight: 700; color: #c7d1e8;
  background: #1b202c; border-bottom: 1px solid #2d3446; display: flex; justify-content: space-between; align-items: center;
}
.replay-log-list { flex: 1; overflow-y: auto; padding: 6px; display: flex; flex-direction: column; gap: 4px; }
.rlog-item {
  padding: 7px 9px; border-radius: 7px; border: 1px solid transparent; background: #1c202c;
  cursor: pointer; font-size: 0.78rem; line-height: 1.35; color: #d6ddf0; transition: background 0.12s ease, border-color 0.12s ease;
}
.rlog-item:hover { background: #252b3b; }
.rlog-item.active { background: #2b344c; border-color: #f0c040; box-shadow: inset 3px 0 0 #f0c040; }
.rlog-main { display: flex; align-items: baseline; gap: 5px; flex-wrap: wrap; }
.rlog-side { display: inline-block; padding: 1px 5px; border-radius: 4px; font-size: 0.68rem; font-weight: 700; }
.rlog-side.me { background: #1e4268; color: #9cd2ff; }
.rlog-side.opp { background: #5c2228; color: #ffb3ba; }
.rlog-side.sys { background: #363c4f; color: #d8dff0; }
.rlog-side.avenge.me { background: linear-gradient(135deg, #78350f, #b45309); color: #fef08a; border: 1px solid rgba(251, 191, 36, 0.55); }
.rlog-side.avenge.opp { background: linear-gradient(135deg, #7f1d1d, #be123c); color: #fecdd3; border: 1px solid rgba(251, 113, 133, 0.55); }
.rlog-side.effect.me { background: linear-gradient(135deg, #4c1d95, #6d28d9); color: #e9d5ff; border: 1px solid rgba(192, 132, 252, 0.5); }
.rlog-side.effect.opp { background: linear-gradient(135deg, #701a75, #9d174d); color: #fbcfe8; border: 1px solid rgba(244, 114, 182, 0.5); }
.rlog-sub { margin-top: 3px; display: flex; flex-wrap: wrap; gap: 4px; font-size: 0.7rem; color: #9ba8c4; }
.rlog-chip { padding: 1px 5px; border-radius: 4px; background: rgba(255, 255, 255, 0.06); }
.rlog-chip.dead { color: #ff9c9c; }
.rlog-chip.sum { color: #7ef2be; }
.rlog-chip.sh { color: #ffe07d; }
.rlog-chip.kw { color: #7dd3fc; }
.rlog-chip.avenge { color: #fcd34d; }
@keyframes replay-shake { 0%, 100% { transform: translateX(0); } 20% { transform: translateX(-6px); } 45% { transform: translateX(6px); } 70% { transform: translateX(-4px); } }
@keyframes replay-pop { 0% { transform: scale(0.75); opacity: 0.2; } 70% { transform: scale(1.06); opacity: 1; } 100% { transform: scale(1); opacity: 1; } }
@keyframes replay-float { 0% { transform: translate(-50%, -25%) scale(0.8); opacity: 0; } 30% { transform: translate(-50%, -55%) scale(1.08); opacity: 1; } 100% { transform: translate(-50%, -62%) scale(1); opacity: 1; } }
@keyframes replay-avenge-pulse { 0% { transform: scale(1); } 38% { transform: scale(1.1); } 100% { transform: scale(1.03); } }
"""

COMBAT_REPLAY_JS = r"""
(function() {
  const dataEl = document.getElementById('combat-replays');
  const i18nEl = document.getElementById('combat-replay-i18n');
  if (!dataEl || !i18nEl) return;
  let replays = {};
  let tr = {};
  try {
    replays = JSON.parse(dataEl.textContent || '{}');
    tr = JSON.parse(i18nEl.textContent || '{}');
  } catch (e) {
    console.error(e);
    return;
  }
  const allKeys = Object.keys(replays);
  if (!allKeys.length) return;

  // Group turn keys by game for prev/next turn navigation within the same game
  const turnsByGame = {};
  allKeys.forEach(k => {
    const r = replays[k];
    const g = r.game;
    if (!turnsByGame[g]) turnsByGame[g] = [];
    turnsByGame[g].push({ key: k, turn: r.turn });
  });
  Object.keys(turnsByGame).forEach(g => {
    turnsByGame[g].sort((a, b) => a.turn - b.turn);
  });

  const modal = document.getElementById('combat-replay-modal');
  const elTurnLabel = document.getElementById('rp-turn-label');
  const elResBadge = document.getElementById('rp-result-badge');
  const elPrevTurn = document.getElementById('rp-prev-turn');
  const elNextTurn = document.getElementById('rp-next-turn');
  const elClose = document.getElementById('rp-close');
  const elArena = document.getElementById('rp-arena');
  const elSvg = document.getElementById('rp-svg');
  const elOppHero = document.getElementById('rp-opp-hero');
  const elMyHero = document.getElementById('rp-my-hero');
  const elOppBoard = document.getElementById('rp-opp-board');
  const elMyBoard = document.getElementById('rp-my-board');
  const elActionText = document.getElementById('rp-action-text');
  const elPhaseBefore = document.getElementById('rp-phase-before');
  const elPhaseAfter = document.getElementById('rp-phase-after');
  const elReplayStep = document.getElementById('rp-replay-step');
  const elFirst = document.getElementById('rp-first');
  const elPrev = document.getElementById('rp-prev');
  const elPlay = document.getElementById('rp-play');
  const elNext = document.getElementById('rp-next');
  const elLast = document.getElementById('rp-last');
  const elScrubber = document.getElementById('rp-scrubber');
  const elCounter = document.getElementById('rp-counter');
  const elLogList = document.getElementById('rp-log-list');
  const elLogCount = document.getElementById('rp-log-count');
  const speedBtns = Array.from(document.querySelectorAll('.replay-speed-btn'));

  const KW_DEFS = [
    { key: 't',  label: tr.kw_taunt || 'Taunt',     icon: '🛡', cls: 'rkw-taunt' },
    { key: 'ds', label: tr.kw_ds || 'Divine Shield', icon: '✨', cls: 'rkw-ds' },
    { key: 'rb', label: tr.kw_reborn || 'Reborn',    icon: '💠', cls: 'rkw-reborn' },
    { key: 'p',  label: tr.kw_poison || 'Poisonous', icon: '☠', cls: 'rkw-poison' },
    { key: 'vn', label: tr.kw_venom || 'Venomous',   icon: '🧪', cls: 'rkw-venom' },
    { key: 'wf', label: tr.kw_wf || 'Windfury',      icon: '💨', cls: 'rkw-wf' },
    { key: 'st', label: tr.kw_stealth || 'Stealth',  icon: '👁', cls: 'rkw-stealth' },
    { key: 'rs', label: tr.kw_resilient || 'Resilient', icon: '🪨', cls: 'rkw-resilient' },
  ];

  let currentKey = null;
  let currentStep = 0;
  let playing = false;
  let speed = 1;
  let timers = [];
  let rafIds = [];

  function fmt(tpl, vars) {
    return String(tpl || '').replace(/\{(\w+)\}/g, (_, k) => (vars[k] != null ? vars[k] : ''));
  }
  function clearTimers() {
    timers.forEach(t => clearTimeout(t));
    timers = [];
    rafIds.forEach(id => cancelAnimationFrame(id));
    rafIds = [];
  }
  function sched(fn, ms) { const id = setTimeout(fn, Math.max(40, ms / speed)); timers.push(id); return id; }
  function schedRaf(fn) { const id = requestAnimationFrame(fn); rafIds.push(id); return id; }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function onlineArtUrl(cid) {
    const base = (typeof ART_BASE !== 'undefined') ? ART_BASE : 'https://art.hearthstonejson.com/v1/256x';
    return cid ? base + '/' + encodeURIComponent(cid) + '.jpg' : '';
  }
  function artUrl(cid) {
    if (!cid) return '';
    if (typeof LOCAL_ART_MAP !== 'undefined' && LOCAL_ART_MAP && LOCAL_ART_MAP[cid]) {
      return LOCAL_ART_MAP[cid];
    }
    return onlineArtUrl(cid);
  }
  window._rpArtErr = function(img, mode) {
    if (!img.dataset.artFb) {
      img.dataset.artFb = '1';
      const fallback = onlineArtUrl(img.dataset.artCid || '');
      if (fallback && img.getAttribute('src') !== fallback) {
        img.src = fallback;
        return;
      }
    }
    img.onerror = null;
    if (mode === 'hero') img.style.visibility = 'hidden';
    else img.style.opacity = 0.2;
  };

  function renderHeroStrip(el, hero, roleLabel, dmgBurst) {
    if (!hero) {
      el.innerHTML = '<div class="replay-hero-left"><div class="replay-hero-meta"><span class="replay-hero-role">' + esc(roleLabel) + '</span><span class="replay-hero-name">' + esc(tr.unknown || 'Unknown') + '</span></div></div>';
      el.classList.remove('hero-hit');
      return;
    }
    const hp = hero.hp != null ? hero.hp : '?';
    const armor = hero.armor || 0;
    const armorHtml = armor > 0 ? '<span class="armor-num">+' + armor + '</span>' : '';
    const burstHtml = dmgBurst ? '<span class="replay-hero-dmg-burst">-' + dmgBurst + '</span>' : '';
    el.classList.toggle('hero-hit', !!dmgBurst);
    el.innerHTML =
      '<div class="replay-hero-left">' +
        '<img class="replay-hero-avatar" src="' + esc(artUrl(hero.cid)) + '" data-art-cid="' + esc(hero.cid) + '" alt="' + esc(hero.name) + '" onerror="window._rpArtErr(this,\'hero\')">' +
        '<div class="replay-hero-meta">' +
          '<span class="replay-hero-role">' + esc(roleLabel) + '</span>' +
          '<span class="replay-hero-name">' + esc(hero.name) + '</span>' +
        '</div>' +
      '</div>' +
      '<div class="replay-hero-hp">' + burstHtml + '<span class="life-hp">♥' + hp + '</span>' + armorHtml + '</div>';
  }

  function buildMinionEl(m, opts) {
    opts = opts || {};
    const div = document.createElement('div');
    const cls = ['rcard'];
    if (m.g) cls.push('golden');
    if (m.t) cls.push('has-taunt');
    if (m.ds) cls.push('has-ds');
    if (m.rb) cls.push('has-reborn');
    if (m.st) cls.push('has-stealth');
    if (m.rs) cls.push('has-resilient');
    if (opts.attacker) cls.push('is-attacker');
    if (opts.defender) cls.push('is-defender');
    if (opts.cleaved) cls.push('is-cleaved');
    if (opts.avengeSrc) cls.push('is-avenge-src');
    if (opts.effectSrc) cls.push('is-effect-src');
    if (opts.effectTarget) cls.push('is-effect-target');
    if (opts.hit) cls.push('is-hit');
    if (opts.dying) cls.push('is-dying');
    if (opts.summoned) cls.push('is-summoned');
    if (opts.buffed) cls.push('is-buffed');
    div.className = cls.join(' ');
    div.dataset.eid = m.id;

    const gainedSet = new Set(opts.gainedKws || []);
    const activeKwLabels = [];
    const pillHtmls = [];
    KW_DEFS.forEach(def => {
      if (m[def.key]) {
        activeKwLabels.push(def.label);
        if (def.key !== 't') {
          const newCls = gainedSet.has(def.key) ? ' rkw-new' : '';
          pillHtmls.push('<span class="rkw-pill ' + def.cls + newCls + '">' + def.icon + ' ' + esc(def.label) + '</span>');
        }
      }
    });
    div.title = m.name + ' (' + m.atk + '/' + m.hp + ')' + (activeKwLabels.length ? ' [' + activeKwLabels.join(tr.tribe_sep || ', ') + ']' : '');

    const tauntCrest = m.t ? '<div class="rcard-taunt-crest' + (gainedSet.has('t') ? ' rkw-new' : '') + '">🛡 ' + esc(tr.kw_taunt || 'Taunt') + '</div>' : '';
    const atkCls = 'rcard-atk' + (opts.atkUp ? ' rcard-stat-up' : '');
    const hpCls = 'rcard-hp' + (m.hp < m.maxHp ? ' damaged' : '') + (opts.hpUp ? ' rcard-stat-up' : '');

    let floats = '';
    if (opts.sourceFloat) floats += '<div class="rcard-float ' + (opts.sourceFloatCls || 'effect') + '">' + esc(opts.sourceFloat) + '</div>';
    if (opts.dmgFloat) floats += '<div class="rcard-float dmg">-' + opts.dmgFloat + '</div>';
    if (opts.shieldFloat) floats += '<div class="rcard-float shield">' + esc(tr.shield_pop) + '</div>';
    if (opts.dying) floats += '<div class="rcard-float dead">' + esc(tr.dead) + '</div>';
    if (opts.summoned) floats += '<div class="rcard-float summon">' + esc(tr.summon) + '</div>';
    if (opts.gainedKws && opts.gainedKws.length) {
      const gainedNames = opts.gainedKws.map(k => {
        const d = KW_DEFS.find(x => x.key === k);
        return d ? '+' + d.label : '';
      }).filter(Boolean).join(' ');
      if (gainedNames) floats += '<div class="rcard-float kwgain">' + esc(gainedNames) + '</div>';
    }

    div.innerHTML =
      tauntCrest +
      '<div class="rcard-art-wrap">' +
        '<img class="rcard-art" src="' + esc(artUrl(m.cid)) + '" data-art-cid="' + esc(m.cid) + '" alt="' + esc(m.name) + '" onerror="window._rpArtErr(this,\'minion\')">' +
      '</div>' +
      '<div class="rcard-name">' + esc(m.name) + '</div>' +
      '<div class="rcard-kw-bar">' + pillHtmls.join('') + '</div>' +
      '<div class="rcard-stats"><span class="' + atkCls + '">' + m.atk + '</span><span class="' + hpCls + '">' + m.hp + '</span></div>' +
      floats;
    return div;
  }

  function renderBoard(el, minions, optsById) {
    el.innerHTML = '';
    if (!minions || !minions.length) {
      el.innerHTML = '<div class="replay-board-empty">' + esc(tr.empty_board) + '</div>';
      return;
    }
    minions.forEach(m => el.appendChild(buildMinionEl(m, (optsById && optsById[m.id]) || {})));
  }

  function clearArrow() { elSvg.innerHTML = ''; }

  function drawAttackArrow(attackerId, defenderId, side) {
    clearArrow();
    const aEl = elArena.querySelector('.rcard[data-eid="' + attackerId + '"]');
    const dEl = elArena.querySelector('.rcard[data-eid="' + defenderId + '"]');
    if (!aEl || !dEl) return null;
    const ar = elArena.getBoundingClientRect();
    const r1 = aEl.getBoundingClientRect();
    const r2 = dEl.getBoundingClientRect();
    const x1 = r1.left + r1.width / 2 - ar.left;
    const y1 = r1.top + r1.height / 2 - ar.top;
    const x2 = r2.left + r2.width / 2 - ar.left;
    const y2 = r2.top + r2.height / 2 - ar.top;
    const color = side === 'ME' ? '#4ec3ff' : '#ff6b6b';

    elSvg.innerHTML =
      '<defs><marker id="rp-arrowhead" markerWidth="10" markerHeight="7" refX="8" refY="3.5" orient="auto">' +
      '<polygon points="0 0, 10 3.5, 0 7" fill="' + color + '" /></marker></defs>' +
      '<line x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '" ' +
      'stroke="' + color + '" stroke-width="4" stroke-linecap="round" stroke-dasharray="8 5" ' +
      'marker-end="url(#rp-arrowhead)" opacity="0.92" />';
    return { aEl, dEl, dx: (x2 - x1) * 0.58, dy: (y2 - y1) * 0.58 };
  }

  function effectMeta(step) {
    const isAvenge = step.triggerType === 'avenge';
    const isDr = step.triggerType === 'deathrattle';
    const isMe = step.side === 'ME';
    const tagLabel = isAvenge
      ? (tr.tag_avenge || '⚡ Avenge')
      : (isDr ? (tr.tag_deathrattle || '💀 DR') : (tr.tag_effect || '✨ Effect'));
    const floatLabel = isAvenge
      ? (tr.float_avenge || '⚡ Avenge!')
      : (isDr ? (tr.float_deathrattle || '💀 Deathrattle!') : (tr.float_effect || '✨ Trigger!'));
    const colors = isAvenge
      ? (isMe
          ? { core: '#fef9c3', main: '#f59e0b', glow: '#f97316', ring: '#fbbf24' }
          : { core: '#ffe4e6', main: '#f43f5e', glow: '#e11d48', ring: '#fb7185' })
      : (isMe
          ? { core: '#f3e8ff', main: '#a855f7', glow: '#7c3aed', ring: '#c084fc' }
          : { core: '#fce7f3', main: '#ec4899', glow: '#be185d', ring: '#f472b6' });
    return {
      isAvenge,
      isDr,
      tagLabel,
      floatLabel,
      badgeCls: (isAvenge ? 'avenge ' : 'effect ') + (isMe ? 'me' : 'opp'),
      floatCls: isAvenge ? 'avenge' : 'effect',
      colors,
    };
  }

  function getEffectTrajectories(step) {
    const ar = elArena.getBoundingClientRect();
    const sEl = elArena.querySelector('.rcard[data-eid="' + step.source + '"]') || (step.side === 'ME' ? elMyHero : elOppHero);
    if (!sEl) return [];
    const sr = sEl.getBoundingClientRect();
    const x1 = sr.left + sr.width / 2 - ar.left;
    const y1 = sr.top + sr.height / 2 - ar.top;
    const targetIds = (step.targets && step.targets.length)
      ? step.targets.map(t => t.id)
      : Array.from(new Set((step.damages || []).map(d => d.id).concat(step.shields || [])));
    const list = [];
    targetIds.forEach((tid, i) => {
      const tEl = elArena.querySelector('.rcard[data-eid="' + tid + '"]');
      if (!tEl) return;
      const trRect = tEl.getBoundingClientRect();
      const x2 = trRect.left + trRect.width / 2 - ar.left;
      const y2 = trRect.top + trRect.height / 2 - ar.top;
      const dx = x2 - x1;
      const dy = y2 - y1;
      const dist = Math.hypot(dx, dy) || 1;
      const arcSign = (dx >= 0 ? -1 : 1) * (i % 2 === 0 ? 1 : -1);
      const arcMag = Math.min(54, Math.max(18, dist * 0.19));
      const cx = (x1 + x2) / 2 + (-dy / dist) * arcMag * arcSign;
      const cy = (y1 + y2) / 2 + (dx / dist) * arcMag * arcSign;
      list.push({ id: tid, x1, y1, cx, cy, x2, y2 });
    });
    return list;
  }

  function quadPt(x1, y1, cx, cy, x2, y2, t) {
    const mt = 1 - t;
    return {
      x: mt * mt * x1 + 2 * mt * t * cx + t * t * x2,
      y: mt * mt * y1 + 2 * mt * t * cy + t * t * y2,
    };
  }

  function subQuadPath(x1, y1, cx, cy, x2, y2, t0, t1) {
    const q0 = quadPt(x1, y1, cx, cy, x2, y2, t0);
    const q2 = quadPt(x1, y1, cx, cy, x2, y2, t1);
    const mt0 = 1 - t0;
    const mt1 = 1 - t1;
    const q1x = mt0 * mt1 * x1 + (mt0 * t1 + t0 * mt1) * cx + t0 * t1 * x2;
    const q1y = mt0 * mt1 * y1 + (mt0 * t1 + t0 * mt1) * cy + t0 * t1 * y2;
    return 'M ' + q0.x.toFixed(1) + ' ' + q0.y.toFixed(1) +
      ' Q ' + q1x.toFixed(1) + ' ' + q1y.toFixed(1) +
      ' ' + q2.x.toFixed(1) + ' ' + q2.y.toFixed(1);
  }

  function drawEffectBeams(step, withBurst) {
    clearArrow();
    const trajs = getEffectTrajectories(step);
    if (!trajs.length) return;
    const c = effectMeta(step).colors;
    let body =
      '<defs>' +
        '<filter id="rp-eff-glow" x="-40%" y="-40%" width="180%" height="180%">' +
          '<feGaussianBlur stdDeviation="4" result="blur" />' +
          '<feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>' +
        '</filter>' +
        '<marker id="rp-eff-arrow" markerUnits="userSpaceOnUse" markerWidth="16" markerHeight="12" refX="13" refY="6" orient="auto">' +
          '<polygon points="0 1, 15 6, 0 11, 3.5 6" fill="' + c.core + '" />' +
        '</marker>' +
      '</defs>';
    trajs.forEach(trj => {
      const d = subQuadPath(trj.x1, trj.y1, trj.cx, trj.cy, trj.x2, trj.y2, 0.08, 0.82);
      body +=
        '<path d="' + d + '" fill="none" stroke="' + c.glow + '" stroke-width="9" stroke-linecap="round" opacity="0.34" filter="url(#rp-eff-glow)" />' +
        '<path d="' + d + '" fill="none" stroke="' + c.main + '" stroke-width="3.8" stroke-linecap="round" opacity="0.92" marker-end="url(#rp-eff-arrow)" />' +
        '<path d="' + d + '" fill="none" stroke="' + c.core + '" stroke-width="1.5" stroke-linecap="round" opacity="0.88" />';
      if (withBurst) {
        body +=
          '<circle cx="' + trj.x2.toFixed(1) + '" cy="' + trj.y2.toFixed(1) + '" r="28" fill="none" stroke="' + c.ring + '" stroke-width="3.5" opacity="0.85" filter="url(#rp-eff-glow)" />' +
          '<circle cx="' + trj.x2.toFixed(1) + '" cy="' + trj.y2.toFixed(1) + '" r="14" fill="' + c.core + '" opacity="0.55" filter="url(#rp-eff-glow)" />';
      }
    });
    elSvg.innerHTML = body;
  }

  function animateEffectProjectiles(step, onImpact) {
    const trajs = getEffectTrajectories(step);
    if (!trajs.length) {
      if (onImpact) onImpact();
      return;
    }
    const c = effectMeta(step).colors;
    const flyDur = Math.max(120, 380 / speed);
    const burstDur = Math.max(90, 220 / speed);
    const startTs = performance.now();
    const defs =
      '<defs>' +
        '<filter id="rp-eff-glow" x="-50%" y="-50%" width="200%" height="200%">' +
          '<feGaussianBlur stdDeviation="4.5" result="blur" />' +
          '<feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>' +
        '</filter>' +
      '</defs>';

    function frameFly(now) {
      const raw = Math.min(1, (now - startTs) / flyDur);
      const p = Math.pow(raw, 1.25);
      const tailStart = Math.max(0, p - 0.44);
      let svg = defs;
      if (raw < 0.45) {
        const sProg = raw / 0.45;
        const sr = 12 + sProg * 28;
        const sop = (1 - sProg) * 0.85;
        svg += '<circle cx="' + trajs[0].x1.toFixed(1) + '" cy="' + trajs[0].y1.toFixed(1) + '" r="' + sr.toFixed(1) +
          '" fill="none" stroke="' + c.ring + '" stroke-width="3" opacity="' + sop.toFixed(2) + '" filter="url(#rp-eff-glow)" />';
      }
      trajs.forEach(trj => {
        const fullD = 'M ' + trj.x1.toFixed(1) + ' ' + trj.y1.toFixed(1) +
          ' Q ' + trj.cx.toFixed(1) + ' ' + trj.cy.toFixed(1) +
          ' ' + trj.x2.toFixed(1) + ' ' + trj.y2.toFixed(1);
        const tailD = subQuadPath(trj.x1, trj.y1, trj.cx, trj.cy, trj.x2, trj.y2, tailStart, p);
        const head = quadPt(trj.x1, trj.y1, trj.cx, trj.cy, trj.x2, trj.y2, p);
        const spark = quadPt(trj.x1, trj.y1, trj.cx, trj.cy, trj.x2, trj.y2, Math.max(0, p - 0.14));
        svg +=
          '<path d="' + fullD + '" fill="none" stroke="' + c.glow + '" stroke-width="2" stroke-dasharray="5 7" opacity="0.32" />' +
          '<path d="' + tailD + '" fill="none" stroke="' + c.glow + '" stroke-width="11" stroke-linecap="round" opacity="0.45" filter="url(#rp-eff-glow)" />' +
          '<path d="' + tailD + '" fill="none" stroke="' + c.main + '" stroke-width="5" stroke-linecap="round" opacity="0.95" />' +
          '<path d="' + tailD + '" fill="none" stroke="' + c.core + '" stroke-width="2.2" stroke-linecap="round" opacity="0.95" />' +
          '<circle cx="' + spark.x.toFixed(1) + '" cy="' + spark.y.toFixed(1) + '" r="4.5" fill="' + c.ring + '" opacity="0.85" />' +
          '<circle cx="' + head.x.toFixed(1) + '" cy="' + head.y.toFixed(1) + '" r="13" fill="' + c.glow + '" opacity="0.55" filter="url(#rp-eff-glow)" />' +
          '<circle cx="' + head.x.toFixed(1) + '" cy="' + head.y.toFixed(1) + '" r="7" fill="' + c.core + '" />';
      });
      elSvg.innerHTML = svg;

      if (raw < 1) {
        schedRaf(frameFly);
      } else {
        if (onImpact) onImpact();
        const impactTs = performance.now();
        function frameBurst(bNow) {
          const b = Math.min(1, (bNow - impactTs) / burstDur);
          let bSvg = defs;
          trajs.forEach(trj => {
            const fullD = 'M ' + trj.x1.toFixed(1) + ' ' + trj.y1.toFixed(1) +
              ' Q ' + trj.cx.toFixed(1) + ' ' + trj.cy.toFixed(1) +
              ' ' + trj.x2.toFixed(1) + ' ' + trj.y2.toFixed(1);
            const rOuter = 12 + b * 44;
            const rInner = 8 + b * 22;
            const op = (1 - b) * 0.92;
            bSvg +=
              '<path d="' + fullD + '" fill="none" stroke="' + c.main + '" stroke-width="3.5" stroke-linecap="round" opacity="' + (0.78 - b * 0.35).toFixed(2) + '" />' +
              '<circle cx="' + trj.x2.toFixed(1) + '" cy="' + trj.y2.toFixed(1) + '" r="' + rOuter.toFixed(1) + '" fill="none" stroke="' + c.ring + '" stroke-width="' + (4.5 - b * 3).toFixed(1) + '" opacity="' + op.toFixed(2) + '" filter="url(#rp-eff-glow)" />' +
              '<circle cx="' + trj.x2.toFixed(1) + '" cy="' + trj.y2.toFixed(1) + '" r="' + rInner.toFixed(1) + '" fill="' + c.core + '" opacity="' + ((1 - b) * 0.65).toFixed(2) + '" />';
          });
          elSvg.innerHTML = bSvg;
          if (b < 1) schedRaf(frameBurst);
          else drawEffectBeams(step, false);
        }
        schedRaf(frameBurst);
      }
    }
    schedRaf(frameFly);
  }

  function stepLabelHtml(step, atkNum) {
    if (step.kind === 'start') {
      return '<span class="rlog-side sys">' + esc(tr.tag_start) + '</span> ' +
        esc(fmt(tr.msg_start, { my: step.my.length, opp: step.opp.length }));
    }
    if (step.kind === 'soc') {
      return '<span class="rlog-side sys">' + esc(tr.tag_soc) + '</span> ' + esc(tr.msg_soc);
    }
    if (step.kind === 'hero_attack') {
      if (step.side === 'ME') {
        return '<span class="rlog-side me">' + esc(tr.tag_end) + '</span> ' +
          esc(fmt(tr.msg_win, { dmg: step.dmg }));
      }
      return '<span class="rlog-side opp">' + esc(tr.tag_end) + '</span> ' +
        esc(fmt(tr.msg_loss, { dmg: step.dmg }));
    }
    if (step.kind === 'effect_damage') {
      const meta = effectMeta(step);
      const sideTxt = step.side === 'ME' ? tr.tag_me : tr.tag_opp;
      const srcStatHtml = step.sStat ? ' (' + esc(step.sStat) + ')' : '';
      const targets = step.targets || [];
      let tgtHtml = '';
      if (targets.length === 1) {
        const t = targets[0];
        const tStatHtml = t.stat ? ' (' + esc(t.stat) + ')' : '';
        const hitTxt = t.dmg > 0 ? ' [-' + t.dmg + ']' : (t.shield ? ' [' + tr.shield_pop + ']' : '');
        tgtHtml = '<strong>' + esc(t.name) + '</strong>' + tStatHtml + esc(hitTxt);
      } else if (targets.length > 1) {
        tgtHtml = '<strong>' + esc(fmt(tr.targets_count || '{n}', { n: targets.length })) + '</strong>';
      }
      return '<span class="rlog-side ' + meta.badgeCls + '">' + esc(meta.tagLabel) + ' ' + esc(sideTxt) + '</span> ' +
        '<strong>' + esc(step.sName) + '</strong>' + srcStatHtml + ' ⚡→ ' + tgtHtml;
    }
    const sideCls = step.side === 'ME' ? 'me' : 'opp';
    const sideTxt = step.side === 'ME' ? tr.tag_me : tr.tag_opp;
    return '<span class="rlog-side ' + sideCls + '">#' + atkNum + ' ' + esc(sideTxt) + '</span> ' +
      '<strong>' + esc(step.aName) + '</strong> (' + esc(step.aStat) + ') → ' +
      '<strong>' + esc(step.dName) + '</strong> (' + esc(step.dStat) + ')';
  }

  function findKwGrants(prevList, nextList) {
    const prevMap = {};
    (prevList || []).forEach(m => { prevMap[m.id] = m; });
    const grants = [];
    (nextList || []).forEach(m => {
      const p = prevMap[m.id];
      if (!p) return;
      KW_DEFS.forEach(def => {
        if (m[def.key] && !p[def.key]) {
          grants.push(def.icon + '+' + def.label + ': ' + m.name);
        }
      });
    });
    return grants;
  }

  function buildLogList(combat) {
    elLogList.innerHTML = '';
    let atkNum = 0;
    const sep = tr.tribe_sep || ', ';
    combat.steps.forEach((step, idx) => {
      if (step.kind === 'attack') atkNum++;
      const item = document.createElement('div');
      item.className = 'rlog-item';
      item.dataset.stepIdx = idx;
      let subHtml = '';
      if (step.kind === 'attack' || step.kind === 'effect_damage') {
        const chips = [];
        const dmgList = step.damages || [];
        if (step.kind === 'attack') {
          if (dmgList.length > 2) chips.push('<span class="rlog-chip">' + esc(fmt(tr.multi_hit, { n: dmgList.length })) + '</span>');
        } else {
          if (dmgList.length > 1) {
            chips.push('<span class="rlog-chip avenge">' + esc(fmt(tr.multi_hit, { n: dmgList.length })) + '</span>');
          } else if (dmgList.length === 1) {
            chips.push('<span class="rlog-chip avenge">' + esc(fmt(tr.effect_dmg_log || '⚡ -{dmg}', { dmg: dmgList[0].dmg })) + '</span>');
          }
        }
        if (step.shields && step.shields.length) chips.push('<span class="rlog-chip sh">' + esc(fmt(tr.shield_pop_log, { n: step.shields.length })) + '</span>');
        if (step.died && step.died.length) chips.push('<span class="rlog-chip dead">💀 ' + step.died.map(d => esc(d.name)).join(sep) + '</span>');
        if (step.summoned && step.summoned.length) chips.push('<span class="rlog-chip sum">' + esc(fmt(tr.summon_log, { names: step.summoned.map(s => s.name).join(sep) })) + '</span>');
        const kwGrants = findKwGrants(step.myBefore, step.myAfter).concat(findKwGrants(step.oppBefore, step.oppAfter));
        if (kwGrants.length) chips.push('<span class="rlog-chip kw">' + kwGrants.map(esc).join(' / ') + '</span>');
        if (chips.length) subHtml = '<div class="rlog-sub">' + chips.join('') + '</div>';
      }
      item.innerHTML = '<div class="rlog-main">' + stepLabelHtml(step, atkNum) + '</div>' + subHtml;
      item.addEventListener('click', () => { stopPlay(); goToStep(idx, true); });
      elLogList.appendChild(item);
    });
    elLogCount.textContent = fmt(tr.steps_count, { n: combat.steps.length });
  }

  function diffOpts(prevList, nextList) {
    const prevMap = {};
    (prevList || []).forEach(m => { prevMap[m.id] = m; });
    const opts = {};
    (nextList || []).forEach(m => {
      const p = prevMap[m.id];
      if (!p) {
        opts[m.id] = { summoned: true };
      } else {
        const gainedKws = KW_DEFS.filter(d => m[d.key] && !p[d.key]).map(d => d.key);
        const atkUp = m.atk > p.atk;
        const hpUp = m.hp > p.hp;
        if (atkUp || hpUp || gainedKws.length) {
          opts[m.id] = { buffed: atkUp || hpUp, atkUp: atkUp, hpUp: hpUp, gainedKws: gainedKws };
        }
      }
    });
    return opts;
  }

  function renderAttackPhase(step, phase) {
    clearArrow();
    elPhaseBefore.classList.toggle('active', phase === 'before');
    elPhaseAfter.classList.toggle('active', phase === 'after');
    if (phase === 'before') {
      const dmgMap = {};
      (step.damages || []).forEach(d => { dmgMap[d.id] = d.dmg; });
      const shieldSet = new Set(step.shields || []);
      const diedSet = new Set((step.died || []).map(d => d.id));
      const opts = {};
      step.myBefore.concat(step.oppBefore).forEach(m => {
        const isA = m.id === step.attacker;
        const isD = m.id === step.defender;
        const dmg = dmgMap[m.id] || 0;
        opts[m.id] = {
          attacker: isA, defender: isD, cleaved: dmg > 0 && !isA && !isD,
          hit: dmg > 0 || shieldSet.has(m.id), dmgFloat: dmg > 0 ? dmg : 0,
          shieldFloat: shieldSet.has(m.id), dying: diedSet.has(m.id),
        };
      });
      renderBoard(elOppBoard, step.oppBefore, opts);
      renderBoard(elMyBoard, step.myBefore, opts);
      schedRaf(() => drawAttackArrow(step.attacker, step.defender, step.side));
    } else {
      renderBoard(elOppBoard, step.oppAfter, diffOpts(step.oppBefore, step.oppAfter));
      renderBoard(elMyBoard, step.myAfter, diffOpts(step.myBefore, step.myAfter));
    }
  }

  function renderEffectPhase(step, phase, skipBeam) {
    if (!skipBeam) clearArrow();
    elPhaseBefore.classList.toggle('active', phase === 'before');
    elPhaseAfter.classList.toggle('active', phase === 'after');
    if (phase === 'before') {
      const meta = effectMeta(step);
      const dmgMap = {};
      (step.damages || []).forEach(d => { dmgMap[d.id] = d.dmg; });
      const shieldSet = new Set(step.shields || []);
      const diedSet = new Set((step.died || []).map(d => d.id));
      const targetSet = new Set((step.targets || []).map(t => t.id));
      const opts = {};
      step.myBefore.concat(step.oppBefore).forEach(m => {
        const isSrc = m.id === step.source;
        const dmg = dmgMap[m.id] || 0;
        const isTgt = targetSet.has(m.id) || dmg > 0 || shieldSet.has(m.id);
        opts[m.id] = {
          avengeSrc: isSrc && meta.isAvenge,
          effectSrc: isSrc && !meta.isAvenge,
          sourceFloat: isSrc ? meta.floatLabel : '',
          sourceFloatCls: meta.floatCls,
          effectTarget: isTgt,
          hit: dmg > 0 || shieldSet.has(m.id),
          dmgFloat: dmg > 0 ? dmg : 0,
          shieldFloat: shieldSet.has(m.id),
          dying: diedSet.has(m.id),
        };
      });
      renderBoard(elOppBoard, step.oppBefore, opts);
      renderBoard(elMyBoard, step.myBefore, opts);
      if (!skipBeam) schedRaf(() => drawEffectBeams(step, false));
    } else {
      renderBoard(elOppBoard, step.oppAfter, diffOpts(step.oppBefore, step.oppAfter));
      renderBoard(elMyBoard, step.myAfter, diffOpts(step.myBefore, step.myAfter));
    }
  }

  function goToStep(idx, animate) {
    clearTimers();
    const combat = replays[currentKey];
    if (!combat || !combat.steps.length) return;
    currentStep = Math.max(0, Math.min(combat.steps.length - 1, idx));
    const step = combat.steps[currentStep];

    elScrubber.value = currentStep;
    elCounter.textContent = (currentStep + 1) + ' / ' + combat.steps.length;
    elFirst.disabled = currentStep === 0;
    elPrev.disabled = currentStep === 0;
    elNext.disabled = currentStep === combat.steps.length - 1;
    elLast.disabled = currentStep === combat.steps.length - 1;

    Array.from(elLogList.children).forEach((el, i) => {
      el.classList.toggle('active', i === currentStep);
      if (i === currentStep) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });

    let atkNum = 0;
    for (let i = 0; i <= currentStep; i++) if (combat.steps[i].kind === 'attack') atkNum++;
    elActionText.innerHTML = stepLabelHtml(step, atkNum);

    const isAtk = step.kind === 'attack';
    const isEff = step.kind === 'effect_damage';
    const hasPhase = isAtk || isEff;
    elPhaseBefore.style.display = hasPhase ? '' : 'none';
    elPhaseAfter.style.display = hasPhase ? '' : 'none';
    elReplayStep.style.display = hasPhase ? '' : 'none';
    if (isEff) {
      elPhaseBefore.textContent = tr.effect_before || tr.phase_before || 'Before';
      elPhaseAfter.textContent = tr.effect_after || tr.phase_after || 'After';
    } else if (isAtk) {
      elPhaseBefore.textContent = tr.phase_before || 'Before';
      elPhaseAfter.textContent = tr.phase_after || 'After';
    }

    const oppBurst = (step.kind === 'hero_attack' && step.side === 'ME') ? step.dmg : 0;
    const myBurst = (step.kind === 'hero_attack' && step.side === 'OPP') ? step.dmg : 0;
    renderHeroStrip(elOppHero, combat.oppHero, tr.opp_hero, oppBurst);
    renderHeroStrip(elMyHero, combat.myHero, tr.my_hero, myBurst);
    clearArrow();

    if (step.kind === 'start') {
      renderBoard(elOppBoard, step.opp, {});
      renderBoard(elMyBoard, step.my, {});
      if (playing) sched(advanceAuto, 750);
      return;
    }
    if (step.kind === 'soc') {
      const prev = combat.steps[currentStep - 1] || { my: [], opp: [] };
      renderBoard(elOppBoard, step.opp, diffOpts(prev.opp, step.opp));
      renderBoard(elMyBoard, step.my, diffOpts(prev.my, step.my));
      if (playing) sched(advanceAuto, 1100);
      return;
    }
    if (step.kind === 'hero_attack') {
      renderBoard(elOppBoard, step.opp, {});
      renderBoard(elMyBoard, step.my, {});
      if (playing) stopPlay();
      return;
    }

    if (isEff) {
      if (animate) {
        const meta = effectMeta(step);
        const preOpts = {};
        if (step.source) {
          preOpts[step.source] = {
            avengeSrc: meta.isAvenge,
            effectSrc: !meta.isAvenge,
            sourceFloat: meta.floatLabel,
            sourceFloatCls: meta.floatCls,
          };
        }
        (step.targets || []).forEach(t => {
          preOpts[t.id] = Object.assign({}, preOpts[t.id], { effectTarget: true });
        });
        renderBoard(elOppBoard, step.oppBefore, preOpts);
        renderBoard(elMyBoard, step.myBefore, preOpts);
        elPhaseBefore.classList.add('active');
        elPhaseAfter.classList.remove('active');
        schedRaf(() => {
          animateEffectProjectiles(step, () => {
            renderEffectPhase(step, 'before', true);
            sched(() => {
              renderEffectPhase(step, 'after', false);
              if (playing) sched(advanceAuto, 820);
            }, 720);
          });
        });
      } else {
        renderEffectPhase(step, 'after', false);
      }
      return;
    }

    if (animate) {
      const preOpts = {};
      preOpts[step.attacker] = { attacker: true };
      preOpts[step.defender] = { defender: true };
      renderBoard(elOppBoard, step.oppBefore, preOpts);
      renderBoard(elMyBoard, step.myBefore, preOpts);
      elPhaseBefore.classList.add('active');
      elPhaseAfter.classList.remove('active');
      schedRaf(() => {
        const info = drawAttackArrow(step.attacker, step.defender, step.side);
        if (info && info.aEl) {
          info.aEl.style.transform = 'translate(' + info.dx.toFixed(1) + 'px,' + info.dy.toFixed(1) + 'px) scale(1.08)';
        }
        sched(() => {
          renderAttackPhase(step, 'before');
          sched(() => {
            renderAttackPhase(step, 'after');
            if (playing) sched(advanceAuto, 820);
          }, 680);
        }, 280);
      });
    } else {
      renderAttackPhase(step, 'after');
    }
  }

  function advanceAuto() {
    const combat = replays[currentKey];
    if (!playing || !combat) return;
    if (currentStep < combat.steps.length - 1) goToStep(currentStep + 1, true);
    else stopPlay();
  }
  function startPlay() {
    const combat = replays[currentKey];
    if (!combat) return;
    if (currentStep >= combat.steps.length - 1) currentStep = 0;
    playing = true;
    elPlay.textContent = tr.pause;
    goToStep(currentStep, true);
  }
  function stopPlay() { playing = false; clearTimers(); elPlay.textContent = tr.play; }

  function openReplay(key) {
    const combat = replays[key];
    if (!combat) return;
    stopPlay();
    currentKey = key;
    const list = turnsByGame[combat.game] || [];
    const tIdx = list.findIndex(x => x.key === key);
    elPrevTurn.disabled = tIdx <= 0;
    elNextTurn.disabled = tIdx < 0 || tIdx >= list.length - 1;
    elTurnLabel.textContent = tr.is_single_game
      ? fmt(tr.turn_label, { turn: combat.turn })
      : fmt(tr.game_turn_label, { game: combat.game, turn: combat.turn });

    if (combat.result === 'WIN') {
      elResBadge.innerHTML = '<span class="combat-res-badge combat-res-win">' + esc(fmt(tr.combat_win, { dmg: combat.dmg })) + '</span>';
    } else if (combat.result === 'LOSS') {
      elResBadge.innerHTML = '<span class="combat-res-badge combat-res-loss">' + esc(fmt(tr.combat_loss, { dmg: combat.dmg })) + '</span>';
    } else {
      elResBadge.innerHTML = '<span class="combat-res-badge combat-res-tie">' + esc(tr.combat_tie) + '</span>';
    }

    elScrubber.max = Math.max(0, combat.steps.length - 1);
    buildLogList(combat);
    modal.classList.add('open');
    document.body.style.overflow = 'hidden';
    goToStep(0, false);
  }
  function closeReplay() { stopPlay(); modal.classList.remove('open'); document.body.style.overflow = ''; }

  document.querySelectorAll('.replay-open-btn').forEach(btn => {
    btn.addEventListener('click', () => openReplay(btn.dataset.replayKey));
  });
  elClose.addEventListener('click', closeReplay);
  modal.addEventListener('click', e => { if (e.target === modal) closeReplay(); });
  elPrevTurn.addEventListener('click', () => {
    const c = replays[currentKey];
    if (!c) return;
    const list = turnsByGame[c.game] || [];
    const i = list.findIndex(x => x.key === currentKey);
    if (i > 0) openReplay(list[i - 1].key);
  });
  elNextTurn.addEventListener('click', () => {
    const c = replays[currentKey];
    if (!c) return;
    const list = turnsByGame[c.game] || [];
    const i = list.findIndex(x => x.key === currentKey);
    if (i >= 0 && i < list.length - 1) openReplay(list[i + 1].key);
  });
  elFirst.addEventListener('click', () => { stopPlay(); goToStep(0, false); });
  elPrev.addEventListener('click', () => { stopPlay(); goToStep(currentStep - 1, false); });
  elNext.addEventListener('click', () => { stopPlay(); goToStep(currentStep + 1, true); });
  elLast.addEventListener('click', () => { stopPlay(); const c = replays[currentKey]; if (c) goToStep(c.steps.length - 1, false); });
  elPlay.addEventListener('click', () => { if (playing) stopPlay(); else startPlay(); });
  elScrubber.addEventListener('input', () => { stopPlay(); goToStep(Number(elScrubber.value), false); });
  elPhaseBefore.addEventListener('click', () => {
    stopPlay();
    const s = replays[currentKey] && replays[currentKey].steps[currentStep];
    if (!s) return;
    if (s.kind === 'attack') renderAttackPhase(s, 'before');
    else if (s.kind === 'effect_damage') renderEffectPhase(s, 'before', false);
  });
  elPhaseAfter.addEventListener('click', () => {
    stopPlay();
    const s = replays[currentKey] && replays[currentKey].steps[currentStep];
    if (!s) return;
    if (s.kind === 'attack') renderAttackPhase(s, 'after');
    else if (s.kind === 'effect_damage') renderEffectPhase(s, 'after', false);
  });
  elReplayStep.addEventListener('click', () => { stopPlay(); goToStep(currentStep, true); });
  speedBtns.forEach(btn => btn.addEventListener('click', () => {
    speed = Number(btn.dataset.speed) || 1;
    speedBtns.forEach(b => b.classList.toggle('active', b === btn));
  }));
  document.addEventListener('keydown', e => {
    if (!modal.classList.contains('open')) return;
    const cardModal = document.getElementById('card-modal');
    if (cardModal && cardModal.classList.contains('open')) return;
    if (e.key === 'Escape') { closeReplay(); e.preventDefault(); }
    else if (e.key === ' ') { if (playing) stopPlay(); else startPlay(); e.preventDefault(); }
    else if (e.key === 'ArrowRight') { stopPlay(); goToStep(currentStep + 1, true); e.preventDefault(); }
    else if (e.key === 'ArrowLeft') { stopPlay(); goToStep(currentStep - 1, false); e.preventDefault(); }
    else if (e.key === 'r' || e.key === 'R') { stopPlay(); goToStep(currentStep, true); e.preventDefault(); }
  });
})();
"""


def localize_combat_replay(replay, game_idx, turn_num, by_card_id, fallback_unknown):
    """戦闘リプレイデータのカード名・ヒーロー名を出力言語のカタログ名へローカライズして返す"""
    if not replay or not replay.get("steps"):
        return None

    def res_name(cid, fallback):
        if cid:
            entry = lookup_card_entry(cid, by_card_id)
            if entry and entry.get("name"):
                return entry["name"]
        return fallback or cid or fallback_unknown

    def loc_hero(h):
        if not h:
            return None
        return {
            "cid": h.get("cid", ""),
            "name": res_name(h.get("cid", ""), h.get("name", "")),
            "hp": h.get("hp"),
            "armor": h.get("armor", 0),
        }

    def loc_minion(m):
        out = dict(m)
        out["name"] = res_name(m.get("cid", ""), m.get("name", ""))
        return out

    def loc_ref(r):
        out = dict(r)
        out["name"] = res_name(r.get("cid", ""), r.get("name", ""))
        out.pop("cid", None)
        return out

    steps = []
    for st in replay["steps"]:
        kind = st.get("kind")
        if kind in ("start", "soc", "hero_attack"):
            ns = dict(st)
            ns["my"] = [loc_minion(m) for m in st.get("my", [])]
            ns["opp"] = [loc_minion(m) for m in st.get("opp", [])]
            steps.append(ns)
        elif kind == "attack":
            ns = {
                "kind": "attack",
                "side": st.get("side"),
                "attacker": st.get("attacker"),
                "defender": st.get("defender"),
                "aName": res_name(st.get("aCid", ""), st.get("aName", "")),
                "dName": res_name(st.get("dCid", ""), st.get("dName", "")),
                "aStat": st.get("aStat", ""),
                "dStat": st.get("dStat", ""),
                "damages": st.get("damages", []),
                "shields": st.get("shields", []),
                "myBefore": [loc_minion(m) for m in st.get("myBefore", [])],
                "oppBefore": [loc_minion(m) for m in st.get("oppBefore", [])],
                "myAfter": [loc_minion(m) for m in st.get("myAfter", [])],
                "oppAfter": [loc_minion(m) for m in st.get("oppAfter", [])],
                "died": [loc_ref(d) for d in st.get("died", [])],
                "summoned": [loc_ref(s) for s in st.get("summoned", [])],
            }
            steps.append(ns)
        elif kind == "effect_damage":
            s_cid = st.get("sCid", "")
            trigger_type = st.get("triggerType") or "effect"
            if trigger_type == "effect" and s_cid:
                s_entry = lookup_card_entry(s_cid, by_card_id)
                if s_entry and s_entry.get("text"):
                    s_txt = s_entry["text"]
                    s_txt_l = s_txt.lower()
                    if "仇討" in s_txt or "avenge (" in s_txt_l or "avenge(" in s_txt_l:
                        trigger_type = "avenge"
            loc_targets = []
            for t in st.get("targets", []):
                loc_targets.append(
                    {
                        "id": t.get("id"),
                        "name": res_name(t.get("cid", ""), t.get("name", "")),
                        "stat": t.get("stat", ""),
                        "side": t.get("side"),
                        "dmg": t.get("dmg", 0),
                        "shield": bool(t.get("shield")),
                    }
                )
            ns = {
                "kind": "effect_damage",
                "triggerType": trigger_type,
                "side": st.get("side"),
                "source": st.get("source"),
                "sCid": s_cid,
                "sName": res_name(s_cid, st.get("sName", "")),
                "sStat": st.get("sStat", ""),
                "targets": loc_targets,
                "damages": st.get("damages", []),
                "shields": st.get("shields", []),
                "myBefore": [loc_minion(m) for m in st.get("myBefore", [])],
                "oppBefore": [loc_minion(m) for m in st.get("oppBefore", [])],
                "myAfter": [loc_minion(m) for m in st.get("myAfter", [])],
                "oppAfter": [loc_minion(m) for m in st.get("oppAfter", [])],
                "died": [loc_ref(d) for d in st.get("died", [])],
                "summoned": [loc_ref(s) for s in st.get("summoned", [])],
            }
            steps.append(ns)

    return {
        "game": game_idx,
        "turn": turn_num,
        "result": replay.get("result", "TIE"),
        "dmg": replay.get("dmg", 0),
        "myHero": loc_hero(replay.get("myHero")),
        "oppHero": loc_hero(replay.get("oppHero")),
        "steps": steps,
    }


def generate_html(
    games,
    output_path,
    card_catalog=None,
    game_numbers=None,
    lang="ja",
    use_local_images=True,
    image_cache_dir=None,
    refresh_cache=False,
    offline=False,
    refreshed_image_keys=None,
):
    """リロールごとの酒場・所持金・グレード・悪夢の恵み・盤面/手札・戦闘結果・ロビー情報をHTML出力する"""
    lang = normalize_lang(lang)
    tr = I18N[lang]
    hs_locale = get_hs_locale(lang)
    tribe_labels = BG_TRIBE_LABELS_BY_LANG[lang]
    discover_source_labels = DISCOVER_SOURCE_LABELS_BY_LANG[lang]
    if card_catalog is None:
        card_catalog = fetch_card_catalog(
            lang=lang,
            refresh_cache=refresh_cache,
            offline=offline,
        )
    if game_numbers is None:
        game_numbers = list(range(1, len(games) + 1))
    dark_gift_db = card_catalog.get("dark_gifts", {})
    by_dbf_id = card_catalog.get("by_dbf_id", {})
    by_card_id = card_catalog.get("by_card_id", {})
    bgs_base = f"https://art.hearthstonejson.com/v1/bgs/latest/{hs_locale}/256x"
    render_base = f"https://art.hearthstonejson.com/v1/render/latest/{hs_locale}/256x"
    used_card_ids = set()
    requested_images = set()
    combat_replays_map = {}
    minion_buffs_map = {}

    def resolve_card_entry(card_id):
        return lookup_card_entry(card_id, by_card_id)

    def resolve_card_name(card_id):
        return lookup_card_name(card_id, by_card_id)

    def build_img_tag(card_id, css_class="", alt=None, lazy=True, is_hero=False, omit_title=False):
        if card_id:
            used_card_ids.add(card_id)
            requested_images.add((card_id, bool(is_hero)))
        safe_cid = html.escape(card_id)
        card_name = resolve_card_name(card_id)
        alt_text = alt if alt is not None else (card_name or card_id)
        if card_name and card_name != card_id:
            title_text = f"{card_name} ({card_id})"
        elif alt_text and alt_text != card_id:
            title_text = f"{alt_text} ({card_id})"
        else:
            title_text = card_id
        safe_alt = html.escape(alt_text)
        safe_title = html.escape(title_text)
        hero_flag = "1" if is_hero else "0"
        src_placeholder = f"\x00BG_IMG_SRC:{hero_flag}:{card_id}\x00" if card_id else ""
        class_attr = f" class='{css_class}'" if css_class else ""
        hero_attr = " data-hero='1'" if is_hero else ""
        lazy_attr = " loading='lazy'" if lazy else ""
        title_attr = "" if omit_title else f" title='{safe_title}'"
        return (
            f"<img{class_attr} src='{src_placeholder}' data-cid='{safe_cid}'{hero_attr} "
            f"onerror='fallbackImg(this)' alt='{safe_alt}'{title_attr}{lazy_attr}>"
        )

    def render_coins(gold, max_gold=None, label=None):
        """所持金をコインSVGアイコン列（JS展開）と数値で描画する"""
        if gold is None:
            return ""
        total_slots = max(gold, max_gold if max_gold is not None else gold)
        spent = max(0, total_slots - gold)
        num_text = f"{gold}/{max_gold}" if max_gold is not None else str(gold)
        label_html = f"<span class='gold-label'>{html.escape(label)}</span>" if label else ""
        gold_title = html.escape(tr["gold_title"].format(num=num_text))
        return (
            f"<span class='gold-group' title='{gold_title}'>"
            f"{label_html}<span class='coin-tray' data-on='{gold}' data-off='{spent}'></span>"
            f"<span class='gold-num'>{num_text}</span>"
            f"</span>"
        )

    def render_tier_badge(tier_start, tier_end, upgrade_cost_start=None):
        """ターン開始時・終了時の酒場グレードと開始時の昇格必要コイン数を描画する"""
        upgraded = tier_end > tier_start
        cls = "tier-badge tier-up" if upgraded else "tier-badge"
        up_tag = "<span class='tier-up-tag'>UP</span>" if upgraded else ""
        tier_cost_label = html.escape(tr["tier_cost_label"])
        tier_cost_title = html.escape(tr["tier_cost_title"])
        tier_label = html.escape(tr["tier_label"])
        tier_val = html.escape(tr["tier_val"].format(start=tier_start, end=tier_end))
        if upgrade_cost_start is not None:
            cost_html = (
                f"<span class='tier-cost' title='{tier_cost_title}'>"
                f"<span class='tier-label'>{tier_cost_label}</span>"
                f"<svg class='coin-icon' viewBox='0 0 24 24'><use href='#coin-on'/></svg>"
                f"<span class='gold-num'>{upgrade_cost_start}</span>"
                f"</span>"
            )
        else:
            cost_html = (
                f"<span class='tier-cost'>"
                f"<span class='tier-label'>{tier_cost_label}</span>"
                f"<span class='tier-max'>MAX</span>"
                f"</span>"
            )
        return (
            f"<span class='{cls}'>"
            f"<span class='tier-label'>{tier_label}</span>"
            f"<span class='tier-val'>{tier_val}</span>"
            f"{up_tag}"
            f"</span>"
            f"{cost_html}"
        )

    race_labels = CARD_RACE_LABELS_BY_LANG[lang]

    def format_buff_delta(atk, hp):
        a_sign = "+" if atk >= 0 else ""
        h_sign = "+" if hp >= 0 else ""
        return f"{a_sign}{atk}/{h_sign}{hp}"

    def render_tavern_buffs(buff_start, buff_end):
        """ロール時点の酒場バフ（全体・種族別・酒場呪文）をバッジ描画する"""
        bs = buff_start or {}
        be = buff_end or bs
        pills = []

        def make_pill(label_text, s_val, e_val, title_text, extra_cls=""):
            s_t = (int(s_val[0]), int(s_val[1]))
            e_t = (int(e_val[0]), int(e_val[1]))
            if s_t == (0, 0) and e_t == (0, 0):
                return
            changed = s_t != e_t
            cls = "tavern-buff-pill"
            if extra_cls:
                cls += f" {extra_cls}"
            if changed:
                cls += " buff-up"
                val_html = (
                    f"<span class='tavern-buff-val'>{html.escape(format_buff_delta(*s_t))}</span>"
                    f"<span class='gold-arrow'>→</span>"
                    f"<span class='tavern-buff-val'>{html.escape(format_buff_delta(*e_t))}</span>"
                )
            else:
                val_html = f"<span class='tavern-buff-val'>{html.escape(format_buff_delta(*s_t))}</span>"
            pills.append(
                f"<span class='{cls}' title='{html.escape(title_text)}'>"
                f"<span class='tavern-buff-label'>{html.escape(label_text)}</span>"
                f"{val_html}"
                f"</span>"
            )

        make_pill(
            tr["tavern_buff_label"],
            bs.get("all", (0, 0)),
            be.get("all", bs.get("all", (0, 0))),
            tr["tavern_buff_title"],
        )

        s_tribes = bs.get("tribes") or {}
        e_tribes = be.get("tribes") if "tribes" in be else s_tribes
        for tk in sorted(set(s_tribes.keys()) | set(e_tribes.keys())):
            t_name = race_labels.get(tk, tk)
            make_pill(
                tr["tavern_buff_tribe_label"].format(tribe=t_name),
                s_tribes.get(tk, (0, 0)),
                e_tribes.get(tk, (0, 0)),
                tr["tavern_buff_title"],
            )

        make_pill(
            tr["tavern_spell_buff_label"],
            bs.get("spell", (0, 0)),
            be.get("spell", bs.get("spell", (0, 0))),
            tr["tavern_spell_buff_title"],
            extra_cls="buff-spell",
        )

        if not pills:
            return ""
        return f"<span class='roll-buff-bar'>{''.join(pills)}</span>"

    def render_dark_gift_box(dg_ids):
        """ミニオンに付与された「悪夢の恵み」効果名と説明を描画する"""
        if not dg_ids:
            return ""
        items = []
        seen = set()
        for dg_cid in dg_ids:
            name, text = dark_gift_db.get(dg_cid, (dg_cid, ""))
            if (name, text) in seen:
                continue
            seen.add((name, text))
            safe_name = html.escape(name)
            safe_text = html.escape(text)
            text_html = f"<div class='dg-desc'>{safe_text}</div>" if safe_text else ""
            items.append(
                f"<div class='dg-effect-box' title='{safe_name}: {safe_text}'>"
                f"<div class='dg-name'>✦ {safe_name}</div>"
                f"{text_html}"
                f"</div>"
            )
        return "".join(items)

    def render_place_badge(game, show_prefix=False):
        """最終順位バッジを描画する"""
        place = game.get("final_place")
        if place is None:
            return ""
        completed = game.get("game_completed", False)
        if place == 1:
            cls = "place-badge place-1st"
            icon = "👑 "
        elif place <= 4:
            cls = "place-badge place-top4"
            icon = ""
        else:
            cls = "place-badge place-bottom"
            icon = ""
        prefix = tr["place_prefix"] if show_prefix else ""
        suffix = "" if completed else tr["place_incomplete_suffix"]
        place_text = format_place(place, lang)
        return f"<span class='{cls}'>{icon}{html.escape(prefix)}{html.escape(place_text)}{html.escape(suffix)}</span>"

    def render_minion_badges(m):
        parts = []
        if m["golden"]:
            parts.append(f"<span class='kw-tag kw-gold'>{html.escape(tr['kw_golden'])}</span>")
        if m["taunt"]:
            parts.append(f"<span class='kw-tag kw-taunt'>{html.escape(tr['kw_taunt'])}</span>")
        if m["divine_shield"]:
            parts.append(f"<span class='kw-tag kw-ds'>{html.escape(tr['kw_ds'])}</span>")
        if m["reborn"]:
            parts.append(f"<span class='kw-tag kw-reborn'>{html.escape(tr['kw_reborn'])}</span>")
        if m["poisonous"]:
            parts.append(f"<span class='kw-tag kw-poison'>{html.escape(tr['kw_poison'])}</span>")
        if m["venomous"]:
            parts.append(f"<span class='kw-tag kw-poison'>{html.escape(tr['kw_venom'])}</span>")
        if m["windfury"]:
            parts.append(f"<span class='kw-tag kw-wf'>{html.escape(tr['kw_wf'])}</span>")
        if m.get("resilient"):
            parts.append(f"<span class='kw-tag kw-resilient'>{html.escape(tr['kw_resilient'])}</span>")
        if not parts:
            return ""
        return f"<div class='kw-row'>{''.join(parts)}</div>"

    def build_minion_buff_summary(m):
        """ミニオンに付与されたエンチャントをマウスオーバー表示用に整理する"""
        enchs = m.get("enchantments") or []
        if not enchs:
            return None

        cid = m.get("card_id", "")
        raw_entry = by_card_id.get(cid)
        base_entry = raw_entry or resolve_card_entry(cid)
        base_atk = base_entry.get("atk") if base_entry else None
        base_hp = base_entry.get("hp") if base_entry else None
        if (
            m.get("golden")
            and raw_entry is None
            and base_entry is not None
            and not str(base_entry.get("id", "")).endswith("_G")
        ):
            if base_atk is not None:
                base_atk *= 2
            if base_hp is not None:
                base_hp *= 2

        stat_groups = {}      # key -> {n, s, da, dh, c, order}
        magnetic_groups = {}  # key -> {n, s, da, dh, c, t, has_stat, order}
        effect_groups = {}    # key -> {n, s, t, v, c, weight, order}

        def resolve_creator_name(cdbf, ename):
            if not cdbf:
                return ""
            c_ent = by_dbf_id.get(cdbf)
            if not c_ent:
                return ""
            if c_ent.get("type") == "ENCHANTMENT":
                return ""
            cname = c_ent.get("name", "")
            if not cname or cname == ename or "DNT" in cname:
                return ""
            return cname

        for order_idx, e in enumerate(enchs):
            ecid = e.get("card_id", "")
            ec = resolve_card_entry(ecid)
            ename = (ec.get("name") if ec else "") or e.get("name") or ecid
            etext = (ec.get("text") if ec else "") or ""
            src_name = resolve_creator_name(e.get("creator_dbf_id") or 0, ename)
            n1 = e.get("n1")
            n2 = e.get("n2")
            has_n = (n1 is not None) or (n2 is not None)
            a = n1 if n1 is not None else 0
            h = n2 if n2 is not None else 0
            is_mag = bool(e.get("magnetic"))
            norm_text = etext.strip().rstrip(".。")

            # 1. 超電磁合体（MAGNETIC=1）
            if is_mag:
                desc = etext
                used_placeholder = False
                if "+0/+0" in desc and has_n:
                    desc = desc.replace("+0/+0", format_buff_delta(a, h))
                    used_placeholder = True
                elif "0ゴールド" in desc and n1 is not None:
                    desc = desc.replace("0ゴールド", f"{n1}ゴールド")
                    used_placeholder = True
                elif "0 Gold" in desc and n1 is not None:
                    desc = desc.replace("0 Gold", f"{n1} Gold")
                    used_placeholder = True
                has_stat = (not used_placeholder) and has_n and (a != 0 or h != 0)
                mk = (ename, src_name, desc, has_stat)
                grp = magnetic_groups.get(mk)
                if grp is None:
                    magnetic_groups[mk] = {
                        "n": ename,
                        "s": src_name,
                        "da": a if has_stat else 0,
                        "dh": h if has_stat else 0,
                        "c": 1,
                        "t": desc,
                        "has_stat": has_stat,
                        "order": order_idx,
                    }
                else:
                    grp["c"] += 1
                    if has_stat:
                        grp["da"] += a
                        grp["dh"] += h
                continue

            # 2. 純粋なステータス加算バフ（同じ付与元・名前で合算）
            is_pure_stat_text = (
                norm_text in ("+0/+0", "+1/+1", "攻撃力・体力が増加", "Increased stats")
                or (ecid.startswith("BG_ShopBuff") and has_n)
            )
            if is_pure_stat_text and has_n and (a != 0 or h != 0):
                sk = (ename, src_name)
                grp = stat_groups.get(sk)
                if grp is None:
                    stat_groups[sk] = {
                        "n": ename,
                        "s": src_name,
                        "da": a,
                        "dh": h,
                        "c": 1,
                        "order": order_idx,
                    }
                else:
                    grp["da"] += a
                    grp["dh"] += h
                    grp["c"] += 1
                continue

            # 3. 呪文抽出（BG36_MidGameEffect_000t30*）の累積計算
            val_str = ""
            weight = 0
            cnt_override = None
            desc = etext
            if ecid.startswith("BG36_MidGameEffect_000t30") and n2 and n2 > 0:
                m_per = re.search(r"\+(\d+)/\+(\d+)", etext)
                if m_per:
                    da = int(m_per.group(1)) * n2
                    dh = int(m_per.group(2)) * n2
                    val_str = format_buff_delta(da, dh)
                    weight = abs(da) + abs(dh)
                    cnt_override = n2
            elif "+0/+0" in desc and has_n:
                desc = desc.replace("+0/+0", format_buff_delta(a, h))
            elif "0/0" in desc and has_n:
                desc = desc.replace("0/0", f"{a}/{h}")
            elif "攻撃力+0" in desc and n1 is not None:
                desc = desc.replace("攻撃力+0", f"攻撃力+{n1}")
            elif "+0 Attack" in desc and n1 is not None:
                desc = desc.replace("+0 Attack", f"+{n1} Attack")
            elif "体力+0" in desc and (n2 is not None or n1 is not None):
                hv = n2 if n2 is not None else n1
                desc = desc.replace("体力+0", f"体力+{hv}")
            elif "+0 Health" in desc and (n2 is not None or n1 is not None):
                hv = n2 if n2 is not None else n1
                desc = desc.replace("+0 Health", f"+{hv} Health")
            elif ("{0}" in desc or "{1}" in desc) and e.get("modular_parts"):
                parts = e["modular_parts"]
                p1 = (by_dbf_id.get(parts[0]) or {}).get("name", "") if len(parts) > 0 and parts[0] else ""
                p2 = (by_dbf_id.get(parts[1]) or {}).get("name", "") if len(parts) > 1 and parts[1] else ""
                if p1 or p2:
                    desc = desc.replace("{0}", p1).replace("{1}", p2)
                else:
                    desc = ""
            elif norm_text == "+0/+0" and not has_n:
                desc = tr["buff_stats_increased"]

            ek = (ename, src_name, desc, val_str)
            grp = effect_groups.get(ek)
            if grp is None:
                effect_groups[ek] = {
                    "n": ename,
                    "s": src_name,
                    "t": desc,
                    "v": val_str,
                    "c": cnt_override if cnt_override is not None else 1,
                    "weight": weight,
                    "order": order_idx,
                }
            else:
                grp["c"] += cnt_override if cnt_override is not None else 1

        # バフ数値を持つ行を大きさ降順で先頭に、残りを付与順で配置
        weighted_rows = []
        plain_rows = []

        for g in stat_groups.values():
            row = {"k": "stat", "n": g["n"], "v": format_buff_delta(g["da"], g["dh"])}
            if g["s"]:
                row["s"] = g["s"]
            if g["c"] > 1:
                row["c"] = g["c"]
            weighted_rows.append((abs(g["da"]) + abs(g["dh"]), -g["order"], row))

        for g in magnetic_groups.values():
            row = {"k": "magnetic", "n": g["n"]}
            if g["s"]:
                row["s"] = g["s"]
            if g["c"] > 1:
                row["c"] = g["c"]
            if g["t"]:
                row["t"] = g["t"]
            if g["has_stat"]:
                row["v"] = format_buff_delta(g["da"], g["dh"])
                weighted_rows.append((abs(g["da"]) + abs(g["dh"]), -g["order"], row))
            else:
                plain_rows.append((g["order"], row))

        for g in effect_groups.values():
            row = {"k": "effect", "n": g["n"]}
            if g["s"]:
                row["s"] = g["s"]
            if g["c"] > 1:
                row["c"] = g["c"]
            if g["v"]:
                row["v"] = g["v"]
            if g["t"]:
                row["t"] = g["t"]
            if g["weight"] > 0:
                weighted_rows.append((g["weight"], -g["order"], row))
            else:
                plain_rows.append((g["order"], row))

        weighted_rows.sort(key=lambda item: (item[0], item[1]), reverse=True)
        plain_rows.sort(key=lambda item: item[0])
        rows = [r for _, _, r in weighted_rows] + [r for _, r in plain_rows]
        if not rows:
            return None

        return {
            "name": resolve_card_name(cid),
            "atk": m["atk"],
            "hp": m["health"],
            "baseAtk": base_atk,
            "baseHp": base_hp,
            "rows": rows,
        }

    def render_minion_card(m):
        cls_list = ["card-item"]
        if m["golden"]:
            cls_list.append("golden")
        if m.get("dark_gifts"):
            cls_list.append("has-dg")
        buff_summary = build_minion_buff_summary(m)
        buff_attr = ""
        stat_cls = "stat-pill"
        info_dot = ""
        if buff_summary is not None:
            bid = str(len(minion_buffs_map))
            minion_buffs_map[bid] = buff_summary
            cls_list.append("has-buffs")
            buff_attr = f" data-buff-id='{bid}'"
            stat_cls = "stat-pill stat-pill-buffed"
            info_dot = "<span class='buff-info-dot' aria-hidden='true'>i</span>"
        return (
            f"<div class='{' '.join(cls_list)}'{buff_attr}>"
            f"{build_img_tag(m['card_id'], omit_title=(buff_summary is not None))}"
            f"<div class='{stat_cls}'>"
            f"<span class='stat-atk'>{m['atk']}</span>"
            f"<span class='stat-hp'>{m['health']}</span>"
            f"{info_dot}"
            f"</div>"
            f"{render_minion_badges(m)}"
            f"{render_dark_gift_box(m.get('dark_gifts', []))}"
            f"</div>"
        )

    def resolve_hero_name(entry):
        return lookup_hero_name(entry, by_card_id, tr["unknown"], used_card_ids=used_card_ids)

    def render_life_span(hp, armor):
        if hp is None:
            return ""
        if hp <= 0:
            return f"<span class='life-dead'>💀 {hp}</span>"
        armor_html = f"<span class='armor-num'>+{armor}</span>" if armor and armor > 0 else ""
        return f"<span class='life-hp'>♥{hp}</span>{armor_html}"

    def render_trinket_chip(dbf_id, slot_label):
        if not dbf_id:
            return ""
        dbf_int = safe_int_or_none(dbf_id)
        info = by_dbf_id.get(dbf_int) if dbf_int is not None else None
        if info:
            cid = info["id"]
            name = html.escape(info["name"])
            desc = html.escape(info["text"])
            thumb = build_img_tag(cid, css_class="trinket-thumb zoomable-img", alt=info["name"])
            return (
                f"<span class='trinket-chip' title='{html.escape(slot_label)}: {name} — {desc}'>"
                f"{thumb}<span class='trinket-slot'>{html.escape(slot_label)}</span>"
                f"<span class='trinket-name'>{name}</span>"
                f"</span>"
            )
        return (
            f"<span class='trinket-chip'>"
            f"<span class='trinket-slot'>{html.escape(slot_label)}</span>"
            f"<span class='trinket-name'>ID:{dbf_id}</span>"
            f"</span>"
        )

    is_single_game = len(games) == 1
    page_title = (
        tr["page_title_single"].format(game_idx=game_numbers[0])
        if is_single_game
        else tr["page_title_multi"]
    )

    html_parts = [
        "<!DOCTYPE html>",
        f"<html lang='{lang}'>",
        "<head>",
        "<meta charset='UTF-8'>",
        f"<title>{html.escape(page_title)}</title>",
        "<style>",
        "  html { --nav-offset: 60px; scroll-behavior: smooth; }",
        "  body { font-family: sans-serif; background: #1a1c23; color: #f0f0f0; padding: 0 20px 20px; margin: 0; }",
        "  h1, h2 { border-bottom: 1px solid #3a3f4b; padding-bottom: 8px; }",
        "  .sticky-nav { position: sticky; top: 0; z-index: 500; background: rgba(20, 22, 30, 0.94); backdrop-filter: blur(6px); border-bottom: 1px solid #343946; margin: 0 -20px 18px; padding: 8px 20px; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }",
        "  .sticky-nav-label { font-size: 0.8em; color: #9aa3b2; margin-right: 4px; }",
        "  .nav-pill { display: inline-flex; align-items: center; gap: 5px; padding: 4px 11px; border-radius: 999px; background: #252936; border: 1px solid #3d4457; color: #e6ecf5; text-decoration: none; font-size: 0.85em; font-weight: bold; transition: background 0.12s, border-color 0.12s; }",
        "  .nav-pill:hover { background: #31384b; border-color: #6ca4f2; color: #fff; }",
        "  .nav-pill-toc { background: #2c261a; border-color: #6b5627; color: #ffd75e; }",
        "  .nav-pill-toc:hover { background: #3d3420; border-color: #ffd100; }",
        "  .toc-box { background: #222631; border: 1px solid #383e4e; border-radius: 8px; padding: 14px 16px; margin-bottom: 24px; scroll-margin-top: var(--nav-offset); }",
        "  .toc-title { font-size: 1.02em; font-weight: bold; color: #ffd100; margin-bottom: 12px; }",
        "  .toc-list { display: flex; flex-direction: column; gap: 10px; }",
        "  .toc-game { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; background: #1b1e27; border: 1px solid #303545; border-radius: 6px; padding: 10px 12px; }",
        "  .toc-game-link { display: inline-flex; align-items: center; gap: 10px; text-decoration: none; color: #f0f4fa; font-weight: bold; min-width: 210px; }",
        "  .toc-game-link:hover .toc-game-name { color: #7fb8ff; text-decoration: underline; }",
        "  .toc-hero-img { width: 42px; height: 42px; object-fit: cover; border-radius: 6px; border: 1px solid #444b5e; display: block; }",
        "  .toc-game-meta { font-size: 0.78em; color: #9aa3b2; font-weight: normal; margin-top: 2px; }",
        "  .toc-turns { display: flex; flex-wrap: wrap; gap: 6px; flex: 1; }",
        "  .toc-turn-link { display: inline-flex; align-items: center; gap: 3px; padding: 3px 8px; border-radius: 5px; background: #262b38; border: 1px solid #3a4154; color: #cfd8e8; text-decoration: none; font-size: 0.78em; font-variant-numeric: tabular-nums; }",
        "  .toc-turn-link:hover { background: #333b4f; border-color: #6ca4f2; color: #fff; }",
        "  .toc-turn-dg { border-color: #7c4db8; background: #281f38; color: #e2c2ff; }",
        "  .toc-turn-dg:hover { background: #372850; border-color: #b25cff; }",
        "  .game-header { display: flex; align-items: center; gap: 16px; margin-bottom: 16px; scroll-margin-top: var(--nav-offset); }",
        "  .game-header h2 { flex: 1; margin: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }",
        "  .place-badge { display: inline-flex; align-items: center; font-size: 0.72em; font-weight: bold; padding: 3px 10px; border-radius: 999px; vertical-align: middle; }",
        "  .toc-game-name { display: flex; align-items: center; gap: 8px; }",
        "  .toc-game-name .place-badge { font-size: 0.78em; padding: 1px 8px; }",
        "  .place-1st { background: #3b2f0b; border: 1px solid #ffd700; color: #ffe46b; box-shadow: 0 0 8px rgba(255, 215, 0, 0.3); }",
        "  .place-top4 { background: #183325; border: 1px solid #4caf50; color: #9cf0be; }",
        "  .place-bottom { background: #301f24; border: 1px solid #8a434e; color: #f0a8b2; }",
        "  .back-to-toc { font-size: 0.82em; color: #ffd75e; text-decoration: none; padding: 4px 10px; border-radius: 999px; border: 1px solid #594a26; background: #262116; white-space: nowrap; }",
        "  .back-to-toc:hover { background: #38301e; border-color: #ffd100; }",
        "  .hero-img { width: 90px; height: auto; aspect-ratio: 256 / 388; object-fit: contain; overflow: hidden; display: block; border-radius: 6px; }",
        "  .game-info-box { background: #222631; border: 1px solid #353b4b; border-radius: 8px; padding: 14px 16px; margin-bottom: 20px; display: flex; flex-direction: column; gap: 14px; }",
        "  .game-info-section { display: flex; flex-direction: column; gap: 6px; }",
        "  .game-info-title { font-size: 0.85em; font-weight: bold; color: #b7c2d4; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }",
        "  .game-info-note { font-size: 0.82em; font-weight: normal; color: #8c96a8; }",
        "  .tribe-rows { display: flex; flex-direction: column; gap: 6px; }",
        "  .tribe-line { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }",
        "  .tribe-line-label { font-size: 0.78em; color: #9aa3b2; min-width: 96px; }",
        "  .tribe-chip { font-size: 0.78em; font-weight: bold; padding: 2px 9px; border-radius: 999px; }",
        "  .tribe-active { background: #1d352a; border: 1px solid #3f8f62; color: #9cf0be; }",
        "  .tribe-ban { background: #311d22; border: 1px solid #7d3642; color: #f09aa6; text-decoration: line-through; }",
        "  .hero-choices-row { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-start; }",
        "  .hero-choice-slot { display: inline-flex; align-items: center; gap: 6px; background: #1a1d26; border: 1px solid #323848; border-radius: 8px; padding: 8px; }",
        "  .hero-choice-slot.is-chosen { border: 2px solid #4caf50; background: #1a271f; box-shadow: 0 0 10px rgba(76, 175, 80, 0.3); }",
        "  .hero-choice-slot.is-locked { opacity: 0.58; }",
        "  .hero-choice-card { width: 96px; }",
        "  .hero-choice-card img { width: 96px; }",
        "  .hero-choice-rerolled-from { opacity: 0.65; width: 82px; }",
        "  .hero-choice-rerolled-from img { width: 82px; }",
        "  .hero-reroll-arrow { color: #7fb8ff; font-weight: bold; font-size: 1.1em; }",
        "  .badge-locked { background: #4b5263; color: #e2e7f0; }",
        "  .badge-reroll-from { background: #3b5998; color: #e8f0ff; }",
        "  .turn-box { background: #252832; border-radius: 8px; padding: 16px; margin-bottom: 24px; scroll-margin-top: var(--nav-offset); }",
        "  .turn-title { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; font-size: 1.2em; font-weight: bold; color: #ffd100; margin-bottom: 12px; }",
        "  .turn-meta { font-size: 0.78em; color: #a0aab8; font-weight: normal; display: inline-flex; flex-wrap: wrap; align-items: center; gap: 10px; }",
        "  .tier-badge { display: inline-flex; align-items: center; gap: 6px; background: #161920; border: 1px solid #3a4254; border-radius: 999px; padding: 2px 10px; }",
        "  .tier-up { border-color: #4caf50; background: #19261d; }",
        "  .tier-label { color: #9aa3b2; font-size: 0.85em; }",
        "  .tier-val { color: #e8edf5; font-weight: bold; font-size: 0.9em; }",
        "  .tier-up-tag { background: #4caf50; color: #fff; font-size: 0.72em; font-weight: bold; padding: 1px 5px; border-radius: 4px; }",
        "  .tier-cost { display: inline-flex; align-items: center; gap: 5px; background: #161920; border: 1px solid #4e4226; border-radius: 999px; padding: 2px 10px; }",
        "  .tier-max { color: #9aa3b2; font-weight: bold; font-size: 0.85em; }",
        "  .roll-block { background: #1e2129; border-left: 4px solid #4a90e2; border-radius: 4px; padding: 12px; margin-bottom: 12px; }",
        "  .roll-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; font-weight: bold; color: #7fb8ff; margin-bottom: 8px; font-size: 0.95em; }",
        "  .roll-gold-bar { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 8px; font-weight: normal; font-size: 0.85em; }",
        "  .gold-group { display: inline-flex; align-items: center; gap: 5px; background: #161920; border: 1px solid #343946; border-radius: 999px; padding: 2px 9px; }",
        "  .gold-label { color: #9aa3b2; font-size: 0.85em; }",
        "  .coin-tray { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 2px; }",
        "  .coin-icon { width: 16px; height: 16px; display: block; flex-shrink: 0; }",
        "  .gold-num { color: #ffd75e; font-weight: bold; font-size: 0.9em; font-variant-numeric: tabular-nums; }",
        "  .gold-arrow { color: #7e889b; font-weight: bold; }",
        "  .roll-title-group { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 8px; }",
        "  .roll-buff-bar { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px; font-weight: normal; font-size: 0.85em; }",
        "  .tavern-buff-pill { display: inline-flex; align-items: center; gap: 5px; background: #182b22; border: 1px solid #3c8c5e; border-radius: 999px; padding: 2px 9px; }",
        "  .tavern-buff-pill.buff-up { border-color: #54c47f; background: #1c3629; box-shadow: 0 0 6px rgba(84, 196, 127, 0.25); }",
        "  .tavern-buff-pill.buff-spell { background: #1c2236; border-color: #5b78c7; }",
        "  .tavern-buff-pill.buff-spell.buff-up { border-color: #7ca0f5; background: #212a44; box-shadow: 0 0 6px rgba(124, 160, 245, 0.25); }",
        "  .tavern-buff-label { color: #9ed9b6; font-size: 0.85em; }",
        "  .tavern-buff-pill.buff-spell .tavern-buff-label { color: #b2c7f5; }",
        "  .tavern-buff-val { color: #6ef5a3; font-weight: bold; font-size: 0.9em; font-variant-numeric: tabular-nums; }",
        "  .tavern-buff-pill.buff-spell .tavern-buff-val { color: #92c0ff; }",
        "  .roll-content { display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start; }",
        "  .sub-group { display: flex; flex-direction: column; }",
        "  .sub-label { font-size: 0.8em; color: #9aa3b2; margin-bottom: 4px; }",
        "  .card-row { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-start; }",
        "  .card-item { position: relative; text-align: center; width: 120px; }",
        "  .card-item img { width: 120px; height: auto; aspect-ratio: 256 / 388; object-fit: contain; overflow: hidden; border-radius: 6px; display: block; cursor: zoom-in; transition: transform 0.12s ease; }",
        "  .card-item img:hover, .hero-img:hover { transform: scale(1.05); }",
        "  .hero-img { cursor: zoom-in; transition: transform 0.12s ease; }",
        "  .card-modal { display: none; position: fixed; inset: 0; z-index: 9999; background: rgba(10, 12, 18, 0.86); backdrop-filter: blur(3px); align-items: center; justify-content: center; padding: 24px; }",
        "  .card-modal.open { display: flex; }",
        "  .card-modal-inner { position: relative; display: flex; flex-direction: column; align-items: center; max-width: 92vw; max-height: 92vh; }",
        "  .card-modal-img { width: min(380px, 82vw); max-height: 76vh; object-fit: contain; border-radius: 10px; filter: drop-shadow(0 12px 28px rgba(0,0,0,0.75)); }",
        "  .card-modal-close { position: absolute; top: -12px; right: -12px; width: 34px; height: 34px; border-radius: 50%; border: 1px solid #555e73; background: #1e222d; color: #fff; font-size: 20px; line-height: 1; cursor: pointer; display: flex; align-items: center; justify-content: center; }",
        "  .card-modal-close:hover { background: #343b4d; }",
        "  .card-modal-extra { margin-top: 10px; max-width: 380px; width: 100%; display: flex; flex-direction: column; align-items: center; gap: 6px; }",
        "  .card-modal-extra .stat-pill { font-size: 1.05em; }",
        "  .card-modal-extra .dg-effect-box { width: 100%; box-sizing: border-box; padding: 8px 12px; }",
        "  .card-modal-extra .dg-name { font-size: 0.95em; }",
        "  .card-modal-extra .dg-desc { font-size: 0.86em; }",
        "  .card-modal-hint { margin-top: 8px; font-size: 0.78em; color: #9aa3b2; }",
        "  .bought img { outline: 3px solid #4caf50; }",
        "  .frozen img { outline: 2px dashed #00bcd4; opacity: 0.9; }",
        "  .golden img { outline: 2px solid #ffd700; box-shadow: 0 0 8px rgba(255, 215, 0, 0.45); }",
        "  .badge { position: absolute; top: 4px; right: 4px; font-size: 0.65em; padding: 2px 5px; border-radius: 3px; font-weight: bold; z-index: 2; }",
        "  .badge-buy { background: #4caf50; color: #fff; }",
        "  .badge-freeze { background: #008ba3; color: #fff; }",
        "  .badge-dg-chosen { background: #b25cff; color: #fff; }",
        "  .badge-discover-chosen { background: #00acc1; color: #fff; }",
        "  .badge-hp-changed { background: #ef6c00; color: #fff; }",
        "  .dg-block { background: #221d2e; border-left: 4px solid #b25cff; border-radius: 4px; padding: 12px; margin-bottom: 12px; }",
        "  .dg-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; font-weight: bold; color: #d7a6ff; margin-bottom: 10px; font-size: 0.95em; }",
        "  .dg-option { width: 148px; background: #191623; border: 1px solid #382e4d; border-radius: 8px; padding: 8px; box-sizing: border-box; }",
        "  .dg-option img { width: 130px; margin: 0 auto; }",
        "  .dg-option-chosen { border: 2px solid #b25cff; background: #261c38; box-shadow: 0 0 12px rgba(178, 92, 255, 0.35); }",
        "  .dg-option-unchosen { opacity: 0.72; }",
        "  .discover-block { background: #19242b; border-left: 4px solid #26c6da; border-radius: 4px; padding: 12px; margin-bottom: 12px; }",
        "  .discover-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; font-weight: bold; color: #7ce8f5; margin-bottom: 10px; font-size: 0.95em; }",
        "  .discover-option { width: 140px; background: #151e24; border: 1px solid #2b444f; border-radius: 8px; padding: 8px; box-sizing: border-box; }",
        "  .discover-option img { width: 122px; margin: 0 auto; }",
        "  .discover-option-chosen { border: 2px solid #26c6da; background: #182b33; box-shadow: 0 0 12px rgba(38, 198, 218, 0.35); }",
        "  .discover-option-unchosen { opacity: 0.72; }",
        "  .discover-opt-name { margin-top: 5px; font-size: 0.74em; color: #d5e8ef; line-height: 1.3; word-break: break-word; }",
        "  .hp-card img { border-radius: 6px; }",
        "  .hp-changed img { outline: 2px solid #ff9800; box-shadow: 0 0 10px rgba(255, 152, 0, 0.45); }",
        "  .hp-changed-pill { display: inline-block; margin-left: 6px; padding: 0 6px; border-radius: 4px; background: #ef6c00; color: #fff; font-size: 0.85em; font-weight: bold; }",
        "  .hp-caption { margin-top: 5px; display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 4px; font-size: 0.74em; color: #e2e8f4; line-height: 1.3; }",
        "  .hp-cost-pill { background: #3b3117; border: 1px solid #b58c28; color: #ffd75e; font-weight: bold; padding: 0 5px; border-radius: 4px; font-size: 0.92em; }",
        "  .dg-effect-box { margin-top: 6px; padding: 4px 6px; border-radius: 5px; background: #2b1f3d; border: 1px solid #6b469e; text-align: left; }",
        "  .dg-name { font-size: 0.73em; font-weight: bold; color: #e0b8ff; line-height: 1.3; }",
        "  .dg-desc { font-size: 0.66em; color: #d5cce6; line-height: 1.35; margin-top: 2px; }",
        "  .has-dg img { outline: 2px solid #b25cff; }",
        "  .golden.has-dg img { outline: 2px solid #ffd700; box-shadow: 0 0 10px rgba(178, 92, 255, 0.7); }",
        "  .end-turn-block { background: #20232d; border-left: 4px solid #f0b429; border-radius: 4px; padding: 12px; margin-top: 14px; }",
        "  .combat-block .end-turn-block { background: #1c1f29; border: 1px solid #353a4a; border-left: 4px solid #f0b429; margin-top: 12px; }",
        "  .end-turn-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; font-weight: bold; color: #f6c453; margin-bottom: 10px; font-size: 0.95em; }",
        "  .end-turn-content { display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start; }",
        "  .stat-pill { display: inline-flex; justify-content: center; gap: 6px; margin-top: 5px; font-size: 0.82em; font-weight: bold; }",
        "  .stat-atk { background: #c58b10; color: #fff; padding: 1px 7px; border-radius: 10px; }",
        "  .stat-hp { background: #b8292f; color: #fff; padding: 1px 7px; border-radius: 10px; }",
        "  .kw-row { display: flex; flex-wrap: wrap; justify-content: center; gap: 3px; margin-top: 4px; }",
        "  .kw-tag { font-size: 0.65em; padding: 1px 5px; border-radius: 3px; font-weight: bold; }",
        "  .kw-gold { background: #d4a017; color: #1a1c23; }",
        "  .kw-taunt { background: #5c667a; color: #fff; }",
        "  .kw-ds { background: #e8c547; color: #1a1c23; }",
        "  .kw-reborn { background: #2f89c5; color: #fff; }",
        "  .kw-poison { background: #2e8b57; color: #fff; }",
        "  .kw-wf { background: #4fa3a5; color: #fff; }",
        "  .kw-resilient { background: #b45309; color: #fff; }",
        "  .empty-note { color: #6c7586; font-size: 0.85em; padding-top: 10px; }",
        "  .zoomable-img { cursor: zoom-in; transition: transform 0.12s ease; }",
        "  .zoomable-img:hover { transform: scale(1.08); }",
        "  .life-pill { display: inline-flex; align-items: center; gap: 5px; background: #161920; border: 1px solid #4d2a30; border-radius: 999px; padding: 2px 10px; font-size: 0.9em; }",
        "  .life-hp { color: #ff7b82; font-weight: bold; font-variant-numeric: tabular-nums; }",
        "  .armor-num { color: #8ec5ff; font-weight: bold; margin-left: 2px; font-variant-numeric: tabular-nums; }",
        "  .life-dead { color: #9c7b80; font-weight: bold; }",
        "  .vs-pill { display: inline-flex; align-items: center; gap: 6px; background: #261b20; border: 1px solid #59353f; border-radius: 999px; padding: 2px 10px; font-size: 0.88em; color: #f5d0d5; }",
        "  .vs-mini-img { width: 20px; height: 20px; border-radius: 4px; object-fit: cover; display: block; }",
        "  .combat-block { background: #241c21; border-left: 4px solid #e05263; border-radius: 4px; padding: 12px; margin-top: 14px; }",
        "  .combat-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; font-weight: bold; color: #ff8f9c; margin-bottom: 10px; font-size: 0.95em; }",
        "  .combat-res-badge { display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 999px; font-size: 0.88em; font-weight: bold; }",
        "  .combat-res-win { background: #1a3b28; border: 1px solid #4caf50; color: #9cf0be; }",
        "  .combat-res-loss { background: #3f1c22; border: 1px solid #e05263; color: #ffb3bc; }",
        "  .combat-res-tie { background: #262c3a; border: 1px solid #5a667d; color: #cbd5e6; }",
        "  .opp-summary-card { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; background: #1b161a; border: 1px solid #3f2d34; border-radius: 6px; padding: 8px 12px; margin-bottom: 10px; }",
        "  .my-summary-card { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; background: #1c1d19; border: 1px solid #544726; border-radius: 6px; padding: 8px 12px; margin-bottom: 10px; }",
        "  .side-tag { font-size: 0.72em; font-weight: bold; padding: 1px 6px; border-radius: 4px; }",
        "  .side-tag-opp { background: #521e27; border: 1px solid #e05263; color: #ffb3bc; }",
        "  .side-tag-me { background: #4d3f12; border: 1px solid #f0b429; color: #ffe57f; }",
        "  .combat-divider { border: none; border-top: 1px dashed #4a3c44; margin: 14px 0 12px; }",
        "  .combat-my-boards { display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start; }",
        "  .hp-inline-list { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }",
        "  .hp-inline-box { display: inline-flex; align-items: center; gap: 8px; background: #141720; border: 1px solid #3b4257; border-radius: 6px; padding: 5px 10px 5px 6px; max-width: 440px; }",
        "  .hp-inline-changed { border-color: #ff9800; background: #241b12; box-shadow: 0 0 8px rgba(255, 152, 0, 0.28); }",
        "  .hp-inline-thumb { width: 42px; height: auto; aspect-ratio: 256 / 388; object-fit: contain; overflow: hidden; border-radius: 5px; display: block; flex-shrink: 0; }",
        "  .hp-inline-meta { display: flex; flex-direction: column; gap: 2px; min-width: 0; }",
        "  .hp-inline-top { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; font-size: 0.8em; }",
        "  .hp-inline-label { color: #8f9bb0; font-size: 0.88em; }",
        "  .hp-inline-name { font-weight: bold; color: #f0f4fa; }",
        "  .hp-inline-desc { font-size: 0.72em; color: #b7c2d4; line-height: 1.35; }",
        "  .opp-hero-thumb { width: 48px; height: 48px; border-radius: 6px; object-fit: cover; display: block; border: 1px solid #5c434d; }",
        "  .my-hero-thumb { width: 48px; height: 48px; border-radius: 6px; object-fit: cover; display: block; border: 1px solid #8a7230; }",
        "  .opp-summary-info { display: flex; flex-direction: column; gap: 4px; flex: 1; min-width: 200px; }",
        "  .opp-summary-top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-weight: bold; color: #f5e6e8; font-size: 0.95em; }",
        "  .opp-meta-chip { font-size: 0.78em; font-weight: normal; background: #262027; border: 1px solid #423540; border-radius: 999px; padding: 1px 8px; color: #d4c6ce; }",
        "  .opp-tier-up { border-color: #4caf50; color: #9cf0be; background: #1b2d22; }",
        "  .trinket-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }",
        "  .trinket-chip { display: inline-flex; align-items: center; gap: 5px; background: #241f30; border: 1px solid #524470; border-radius: 6px; padding: 2px 7px 2px 3px; font-size: 0.78em; color: #e2d6fa; }",
        "  .trinket-thumb { width: 22px; height: 22px; border-radius: 4px; object-fit: cover; display: block; }",
        "  .trinket-slot { font-size: 0.85em; color: #a796cc; font-weight: bold; }",
        "  .trinket-name { font-weight: bold; }",
        "  .lb-details { margin-top: 12px; background: #1c1f28; border: 1px solid #333847; border-radius: 6px; padding: 8px 12px; }",
        "  .lb-details summary { cursor: pointer; font-size: 0.86em; font-weight: bold; color: #b7c4d9; user-select: none; }",
        "  .lb-details summary:hover { color: #e4ecfa; }",
        "  .lb-table-wrap { overflow-x: auto; margin-top: 8px; }",
        "  .lb-table { width: 100%; border-collapse: collapse; font-size: 0.82em; }",
        "  .lb-table th { text-align: left; color: #8f9bb0; border-bottom: 1px solid #343a4a; padding: 5px 8px; white-space: nowrap; }",
        "  .lb-table td { border-bottom: 1px solid #282d3a; padding: 5px 8px; vertical-align: middle; }",
        "  .lb-row-me { background: rgba(255, 209, 0, 0.08); }",
        "  .lb-row-opp { background: rgba(224, 82, 99, 0.12); }",
        "  .lb-row-dead { opacity: 0.55; }",
        "  .lb-hero-cell { display: inline-flex; align-items: center; gap: 7px; white-space: nowrap; }",
        "  .lb-hero-img { width: 28px; height: 28px; border-radius: 5px; object-fit: cover; display: block; }",
        "  .lb-tag-me { background: #594a14; border: 1px solid #ffd100; color: #ffe573; font-size: 0.78em; padding: 0 5px; border-radius: 4px; font-weight: bold; }",
        "  .lb-tag-opp { background: #521e27; border: 1px solid #e05263; color: #ffb3bc; font-size: 0.78em; padding: 0 5px; border-radius: 4px; font-weight: bold; }",
        MINION_BUFF_CSS,
        COMBAT_REPLAY_CSS,
        "</style>",
        "<script>",
        f"const BGS_BASE = 'https://art.hearthstonejson.com/v1/bgs/latest/{hs_locale}/256x';",
        f"const RENDER_BASE = 'https://art.hearthstonejson.com/v1/render/latest/{hs_locale}/256x';",
        "const ART_BASE = 'https://art.hearthstonejson.com/v1/256x';",
        "const LOCAL_ART_MAP = \x00BG_LOCAL_ART_MAP\x00;",
        "function fallbackImg(img) {",
        "  if (!img.dataset.fbInit) {",
        "    const cid = img.dataset.cid || '';",
        "    const isHero = img.dataset.hero === '1';",
        "    const onlineCands = isHero",
        "      ? [`${RENDER_BASE}/${cid}.png`, `${BGS_BASE}/${cid}.png`, `${ART_BASE}/${cid}.jpg`]",
        "      : [",
        "          `${BGS_BASE}/${cid}.png`,",
        "          `${RENDER_BASE}/${cid}.png`,",
        "          ...(cid.endsWith('_G') ? [`${BGS_BASE}/${cid.slice(0, -2)}.png`] : []),",
        "          `${ART_BASE}/${cid}.jpg`,",
        "        ];",
        "    const curSrc = img.getAttribute('src') || '';",
        "    const cands = onlineCands.filter(u => u !== curSrc);",
        "    img.dataset.fallbacks = cands.join('|');",
        "    img.dataset.fbInit = '1';",
        "  }",
        "  const list = (img.dataset.fallbacks || '').split('|').filter(Boolean);",
        "  if (list.length > 0) {",
        "    img.src = list.shift();",
        "    img.dataset.fallbacks = list.join('|');",
        "  } else {",
        "    img.onerror = null;",
        "  }",
        "}",
        "function renderCoinTrays() {",
        "  const onSvg = \"<svg class='coin-icon' viewBox='0 0 24 24'><use href='#coin-on'/></svg>\";",
        "  const offSvg = \"<svg class='coin-icon' viewBox='0 0 24 24'><use href='#coin-off'/></svg>\";",
        "  document.querySelectorAll('.coin-tray[data-on]').forEach(el => {",
        "    const on = parseInt(el.dataset.on || '0', 10);",
        "    const off = parseInt(el.dataset.off || '0', 10);",
        "    el.innerHTML = onSvg.repeat(Math.max(0, on)) + offSvg.repeat(Math.max(0, off));",
        "  });",
        "}",
        "function updateNavOffset() {",
        "  const nav = document.querySelector('.sticky-nav');",
        "  if (!nav) return;",
        "  const h = Math.ceil(nav.getBoundingClientRect().height) + 12;",
        "  document.documentElement.style.setProperty('--nav-offset', `${h}px`);",
        "}",
        "document.addEventListener('DOMContentLoaded', function() {",
        "  renderCoinTrays();",
        "  updateNavOffset();",
        "  const nav = document.querySelector('.sticky-nav');",
        "  if (nav && typeof ResizeObserver !== 'undefined') {",
        "    new ResizeObserver(updateNavOffset).observe(nav);",
        "  }",
        "});",
        "window.addEventListener('resize', updateNavOffset);",
        "function openCardModal(img) {",
        "  if (window.hideMinionBuffTooltip) window.hideMinionBuffTooltip();",
        "  const modal = document.getElementById('card-modal');",
        "  const modalImg = document.getElementById('card-modal-img');",
        "  const extra = document.getElementById('card-modal-extra');",
        "  const baseSrc = img.currentSrc || img.src;",
        "  const hiRes = /^https?:\\/\\//.test(baseSrc) ? baseSrc.replace('/256x/', '/512x/') : baseSrc;",
        "  modalImg.onerror = function() { modalImg.onerror = null; modalImg.src = baseSrc; };",
        "  modalImg.src = hiRes;",
        "  modalImg.alt = img.alt || '';",
        "  extra.innerHTML = '';",
        "  const cardItem = img.closest('.card-item');",
        "  if (cardItem) {",
        "    cardItem.querySelectorAll('.stat-pill, .kw-row, .dg-effect-box').forEach(el => {",
        "      extra.appendChild(el.cloneNode(true));",
        "    });",
        "    if (cardItem.dataset.buffId && window.renderMinionBuffModalPanel) {",
        "      const panel = window.renderMinionBuffModalPanel(cardItem.dataset.buffId);",
        "      if (panel) extra.appendChild(panel);",
        "    }",
        "  }",
        "  modal.classList.add('open');",
        "}",
        "function closeCardModal() {",
        "  const modal = document.getElementById('card-modal');",
        "  if (modal) modal.classList.remove('open');",
        "}",
        "document.addEventListener('click', function(e) {",
        "  const img = e.target.closest('.card-item img, .hero-img, .zoomable-img');",
        "  if (img) { openCardModal(img); return; }",
        "  if (e.target.id === 'card-modal' || e.target.id === 'card-modal-close') { closeCardModal(); }",
        "});",
        "document.addEventListener('keydown', function(e) {",
        "  if (e.key === 'Escape') closeCardModal();",
        "});",
        "</script>",
        "</head>",
        "<body>",
        # コインSVGシンボル定義（インラインなのでオフラインでも表示可能）
        "<svg xmlns='http://www.w3.org/2000/svg' width='0' height='0' style='position:absolute;width:0;height:0;overflow:hidden' aria-hidden='true'>",
        "  <defs>",
        "    <radialGradient id='coin-gold-grad' cx='35%' cy='30%' r='70%'>",
        "      <stop offset='0%' stop-color='#fff6b8'/>",
        "      <stop offset='45%' stop-color='#f7c631'/>",
        "      <stop offset='100%' stop-color='#b87409'/>",
        "    </radialGradient>",
        "    <symbol id='coin-on' viewBox='0 0 24 24'>",
        "      <circle cx='12' cy='12' r='10.5' fill='url(#coin-gold-grad)' stroke='#7a4a04' stroke-width='1.5'/>",
        "      <circle cx='12' cy='12' r='7.4' fill='none' stroke='#fff1a6' stroke-width='1.2' opacity='0.85'/>",
        "      <polygon points='12,6.8 13.5,10.2 17.2,10.5 14.3,12.8 15.2,16.4 12,14.5 8.8,16.4 9.7,12.8 6.8,10.5 10.5,10.2' fill='#9c5b04' opacity='0.75'/>",
        "    </symbol>",
        "    <symbol id='coin-off' viewBox='0 0 24 24'>",
        "      <circle cx='12' cy='12' r='10.5' fill='#282d38' stroke='#4a5264' stroke-width='1.5'/>",
        "      <circle cx='12' cy='12' r='7.4' fill='none' stroke='#3b4252' stroke-width='1.2'/>",
        "    </symbol>",
        "  </defs>",
        "</svg>",
        f"<nav class='sticky-nav' aria-label='{html.escape(tr['nav_aria'])}'>",
        f"  <span class='sticky-nav-label'>{html.escape(tr['nav_label'])}</span>",
        f"  <a class='nav-pill nav-pill-toc' href='#toc'>{html.escape(tr['nav_toc'])}</a>",
    ]

    for game_idx, game in zip(game_numbers, games):
        turn_count = len(game["turns"])
        place = game.get("final_place")
        place_str = (
            tr["nav_place_prefix"].format(place=format_place(place, lang))
            if place is not None
            else ""
        )
        pill_text = tr["nav_game_pill"].format(
            game_idx=game_idx, place_str=place_str, turns=turn_count
        )
        html_parts.append(
            f"  <a class='nav-pill' href='#game-{game_idx}'>{html.escape(pill_text)}</a>"
        )
    html_parts.append("</nav>")
    html_parts.append(f"<h1>{html.escape(tr['h1_title'])}</h1>")

    # 目次（各試合＋各ターンへのジャンプ）
    toc_title = (
        tr["toc_title_single"].format(game_idx=game_numbers[0])
        if is_single_game
        else tr["toc_title_multi"].format(count=len(games))
    )
    html_parts.append("<div id='toc' class='toc-box'>")
    html_parts.append(f"<div class='toc-title'>{html.escape(toc_title)}</div>")
    html_parts.append("<div class='toc-list'>")
    for game_idx, game in zip(game_numbers, games):
        sorted_turns = sorted(game["turns"].keys())
        max_tier = max((game["turns"][t]["tier_end"] for t in sorted_turns), default=1)
        dg_count = sum(len(game["turns"][t]["dark_gifts"]) for t in sorted_turns)
        hero_thumb = (
            build_img_tag(
                game["hero_card_id"],
                css_class="toc-hero-img",
                alt=resolve_card_name(game["hero_card_id"]) or f"Game {game_idx} Hero",
                lazy=False,
                is_hero=True,
            )
            if game["hero_card_id"]
            else ""
        )
        dg_summary = tr["toc_dg_summary"].format(count=dg_count) if dg_count else ""
        ban_summary = ""
        if len(game["active_tribes"]) >= 5 and game["banned_tribes"]:
            ban_names = tr["tribe_sep"].join(tribe_labels.get(t, t) for t in game["banned_tribes"])
            ban_summary = tr["toc_ban_summary"].format(names=ban_names)
        toc_place_badge = render_place_badge(game, show_prefix=False)
        game_heading_txt = html.escape(tr["game_heading"].format(game_idx=game_idx))
        toc_meta_txt = html.escape(
            tr["toc_game_meta"].format(
                turns=len(sorted_turns),
                max_tier=max_tier,
                dg=dg_summary,
                ban=ban_summary,
            )
        )
        html_parts.append("<div class='toc-game'>")
        html_parts.append(
            f"<a class='toc-game-link' href='#game-{game_idx}'>"
            f"{hero_thumb}"
            f"<span>"
            f"<div class='toc-game-name'><span>{game_heading_txt}</span>{toc_place_badge}</div>"
            f"<div class='toc-game-meta'>{toc_meta_txt}</div>"
            f"</span>"
            f"</a>"
        )
        html_parts.append("<div class='toc-turns'>")
        for t in sorted_turns:
            td = game["turns"][t]
            has_dg = bool(td["dark_gifts"])
            t_cls = "toc-turn-link toc-turn-dg" if has_dg else "toc-turn-link"
            dg_mark = "✦" if has_dg else ""
            turn_title_attr = html.escape(
                tr["toc_turn_title"].format(
                    game_idx=game_idx,
                    turn=t,
                    t_start=td["tier_start"],
                    t_end=td["tier_end"],
                )
            )
            html_parts.append(
                f"<a class='{t_cls}' href='#game-{game_idx}-turn-{t}' title='{turn_title_attr}'>"
                f"T{t}{dg_mark}</a>"
            )
        html_parts.append("</div></div>")
    html_parts.append("</div></div>")

    def resolve_discover_source_label(disc_ev):
        return lookup_discover_source(
            disc_ev,
            discover_source_labels,
            by_card_id,
            tr["discover_default"],
            used_card_ids=used_card_ids,
        )

    def append_dark_gift_block(dg_ev):
        r_idx = dg_ev["roll_index"]
        timing = (
            tr["timing_before_reroll"]
            if r_idx == 0
            else tr["timing_after_reroll"].format(n=r_idx)
        )
        dg_gold_html = render_coins(dg_ev["gold"], dg_ev["max_gold"], label=tr["gold_on_discover"])
        chosen_set = set(
            dg_ev.get("chosen_eids")
            or ([dg_ev["chosen_eid"]] if dg_ev.get("chosen_eid") else [])
        )
        dg_hdr_txt = html.escape(tr["dg_header"].format(timing=timing))
        chosen_badge_txt = html.escape(tr["badge_chosen"])
        html_parts.append("<div class='dg-block'>")
        html_parts.append(
            f"<div class='dg-header'>"
            f"<span>{dg_hdr_txt}</span>"
            f"<span class='roll-gold-bar'>{dg_gold_html}</span>"
            f"</div>"
        )
        html_parts.append("<div class='card-row'>")
        for opt in dg_ev["options"]:
            is_chosen = opt["eid"] in chosen_set
            cls_list = ["card-item", "dg-option"]
            cls_list.append("dg-option-chosen" if is_chosen else "dg-option-unchosen")
            if opt["golden"]:
                cls_list.append("golden")
            badge_html = (
                f"<span class='badge badge-dg-chosen'>{chosen_badge_txt}</span>"
                if is_chosen
                else ""
            )
            html_parts.append(
                f"<div class='{' '.join(cls_list)}'>"
                f"{badge_html}"
                f"{build_img_tag(opt['card_id'])}"
                f"{render_dark_gift_box(opt['dark_gifts'])}"
                f"</div>"
            )
        html_parts.append("</div></div>")

    def append_discover_block(disc_ev):
        r_idx = disc_ev["roll_index"]
        timing = (
            tr["timing_before_reroll"]
            if r_idx == 0
            else tr["timing_after_reroll"].format(n=r_idx)
        )
        src_label = resolve_discover_source_label(disc_ev)
        disc_gold_html = render_coins(
            disc_ev["gold"], disc_ev["max_gold"], label=tr["gold_on_discover"]
        )
        chosen_set = set(
            disc_ev.get("chosen_eids")
            or ([disc_ev["chosen_eid"]] if disc_ev.get("chosen_eid") else [])
        )
        disc_hdr_txt = html.escape(tr["discover_header"].format(src=src_label, timing=timing))
        chosen_badge_txt = html.escape(tr["badge_chosen"])
        html_parts.append("<div class='discover-block'>")
        html_parts.append(
            f"<div class='discover-header'>"
            f"<span>{disc_hdr_txt}</span>"
            f"<span class='roll-gold-bar'>{disc_gold_html}</span>"
            f"</div>"
        )
        html_parts.append("<div class='card-row'>")
        for opt in disc_ev["options"]:
            is_chosen = opt["eid"] in chosen_set
            cls_list = ["card-item", "discover-option"]
            cls_list.append("discover-option-chosen" if is_chosen else "discover-option-unchosen")
            if opt.get("golden"):
                cls_list.append("golden")
            badge_html = (
                f"<span class='badge badge-discover-chosen'>{chosen_badge_txt}</span>"
                if is_chosen
                else ""
            )
            opt_cid = opt.get("card_id", "")
            opt_name = (
                resolve_card_name(opt_cid) if opt_cid else ""
            ) or opt.get("name") or opt_cid
            if opt_cid and opt_name == opt_cid and opt.get("name"):
                opt_name = opt["name"]
            img_html = build_img_tag(opt_cid, alt=opt_name) if opt_cid else ""
            name_html = (
                f"<div class='discover-opt-name'>{html.escape(opt_name)}</div>"
                if opt_name
                else ""
            )
            html_parts.append(
                f"<div class='{' '.join(cls_list)}'>"
                f"{badge_html}"
                f"{img_html}"
                f"{name_html}"
                f"{render_dark_gift_box(opt.get('dark_gifts', []))}"
                f"</div>"
            )
        html_parts.append("</div></div>")

    for game_idx, game in zip(game_numbers, games):
        html_parts.append(f"<div id='game-{game_idx}' class='game-header'>")
        if game["hero_card_id"]:
            html_parts.append(
                build_img_tag(
                    game["hero_card_id"],
                    css_class="hero-img",
                    alt=resolve_card_name(game["hero_card_id"]) or "Hero",
                    lazy=False,
                    is_hero=True,
                )
            )
        header_place_badge = render_place_badge(game, show_prefix=True)
        game_heading_txt = html.escape(tr["game_heading"].format(game_idx=game_idx))
        html_parts.append(f"<h2><span>{game_heading_txt}</span>{header_place_badge}</h2>")
        html_parts.append(f"<a class='back-to-toc' href='#toc'>{html.escape(tr['back_to_toc'])}</a>")
        html_parts.append("</div>")

        # 試合情報（種族BAN・開始時ヒーロー選択肢）
        if game["active_tribes"] or game["hero_choices"]:
            html_parts.append("<div class='game-info-box'>")

            # 種族（出現 / BAN）
            if game["active_tribes"] or game["banned_tribes"]:
                active_cnt = len(game["active_tribes"])
                is_complete = active_cnt >= 5
                active_label = html.escape(
                    tr["active_tribes_complete"].format(cnt=active_cnt)
                    if is_complete
                    else tr["active_tribes_partial"].format(cnt=active_cnt)
                )
                ban_label = html.escape(
                    tr["banned_tribes_complete"].format(cnt=len(game["banned_tribes"]))
                    if is_complete
                    else tr["banned_tribes_partial"].format(cnt=len(game["banned_tribes"]))
                )
                note_txt = tr["tribe_note_complete"] if is_complete else tr["tribe_note_partial"]
                note_html = f"<span class='game-info-note'>{html.escape(note_txt)}</span>"
                active_chips = "".join(
                    f"<span class='tribe-chip tribe-active'>{html.escape(tribe_labels.get(t, t))}</span>"
                    for t in game["active_tribes"]
                )
                ban_chips = "".join(
                    f"<span class='tribe-chip tribe-ban'>{html.escape(tribe_labels.get(t, t))}</span>"
                    for t in game["banned_tribes"]
                )
                html_parts.append("<div class='game-info-section'>")
                html_parts.append(
                    f"<div class='game-info-title'>{html.escape(tr['tribe_section_title'])} {note_html}</div>"
                )
                html_parts.append("<div class='tribe-rows'>")
                html_parts.append(
                    f"<div class='tribe-line'><span class='tribe-line-label'>{active_label}</span>{active_chips}</div>"
                )
                html_parts.append(
                    f"<div class='tribe-line'><span class='tribe-line-label'>{ban_label}</span>{ban_chips}</div>"
                )
                html_parts.append("</div></div>")

            # 開始時ヒーロー選択肢
            if game["hero_choices"]:
                html_parts.append("<div class='game-info-section'>")
                html_parts.append(
                    f"<div class='game-info-title'>{html.escape(tr['hero_choices_title'])}</div>"
                )
                html_parts.append("<div class='hero-choices-row'>")
                # 選択可能（未ロック）を先、ロック枠を後に並べる
                ordered_heroes = sorted(game["hero_choices"], key=lambda h: (h["locked"], not h["chosen"]))
                for h_opt in ordered_heroes:
                    slot_cls = ["hero-choice-slot"]
                    if h_opt["chosen"]:
                        slot_cls.append("is-chosen")
                    if h_opt["locked"]:
                        slot_cls.append("is-locked")
                    html_parts.append(f"<div class='{' '.join(slot_cls)}'>")
                    hist = h_opt["history"]
                    if len(hist) > 1:
                        # リロール前のヒーローを表示
                        for prev_cid in hist[:-1]:
                            html_parts.append(
                                f"<div class='card-item hero-choice-rerolled-from'>"
                                f"<span class='badge badge-reroll-from'>{html.escape(tr['badge_reroll_from'])}</span>"
                                f"{build_img_tag(prev_cid, is_hero=True)}"
                                f"</div>"
                                f"<span class='hero-reroll-arrow'>→</span>"
                            )
                    badge_html = ""
                    if h_opt["chosen"]:
                        badge_html = f"<span class='badge badge-buy'>{html.escape(tr['badge_chosen'])}</span>"
                    elif h_opt["locked"]:
                        badge_html = f"<span class='badge badge-locked'>{html.escape(tr['badge_locked'])}</span>"
                    html_parts.append(
                        f"<div class='card-item hero-choice-card'>"
                        f"{badge_html}"
                        f"{build_img_tag(h_opt['final_card_id'], is_hero=True)}"
                        f"</div>"
                    )
                    html_parts.append("</div>")
                html_parts.append("</div></div>")

            html_parts.append("</div>")

        prev_hp_keys = None
        for turn in sorted(game["turns"].keys()):
            t_data = game["turns"][turn]
            rolls = t_data["rolls"]
            choice_events_by_roll = group_choice_events_by_roll(t_data)

            start_gold_html = render_coins(
                t_data["gold_start"], t_data["max_gold_start"], label=tr["gold_start_label"]
            )
            tier_html = render_tier_badge(
                t_data["tier_start"], t_data["tier_end"], t_data["upgrade_cost_start"]
            )
            reroll_meta = html.escape(tr["reroll_meta"].format(cnt=max(0, len(rolls) - 1)))

            # ターン見出し用の自ライフ（ターン開始時）＆対戦相手プレビュー
            life_header_html = ""
            combat = t_data.get("combat")
            hp_for_header = (
                t_data.get("my_hp_start")
                or (combat.get("my_hp_before") if combat else None)
                or t_data.get("my_hp_end_recruit")
            )
            if hp_for_header:
                life_header_html = (
                    f"<span class='life-pill' title='{html.escape(tr['life_header_title'])}'>"
                    f"<span class='tier-label'>{html.escape(tr['life_label'])}</span>"
                    f"{render_life_span(hp_for_header[0], hp_for_header[1])}"
                    f"</span>"
                )
            opp_preview_html = ""
            opp_entry = next((p for p in t_data.get("leaderboard", []) if p["is_opponent"]), None)
            if opp_entry:
                opp_name = html.escape(resolve_hero_name(opp_entry))
                opp_thumb = build_img_tag(
                    opp_entry["card_id"],
                    css_class="vs-mini-img zoomable-img",
                    alt=resolve_hero_name(opp_entry),
                    is_hero=True,
                )
                opp_tier_txt = f"★{opp_entry['tier_start']}→★{opp_entry['tier_end']}"
                opp_preview_html = (
                    f"<span class='vs-pill' title='{html.escape(tr['opp_preview_title'])}'>"
                    f"{opp_thumb}<span>VS {opp_name} ({opp_tier_txt})</span>"
                    f"</span>"
                )

            html_parts.append(f"<div id='game-{game_idx}-turn-{turn}' class='turn-box'>")
            html_parts.append(
                f"<div class='turn-title'>"
                f"<span>{html.escape(tr['turn_heading'].format(turn=turn))}</span>"
                f"<span class='turn-meta'>{tier_html}{start_gold_html}{life_header_html}{opp_preview_html}<span>({reroll_meta})</span></span>"
                f"</div>"
            )

            rendered_choice_rolls = set()
            for roll in rolls:
                idx = roll["roll_index"]
                roll_label = html.escape(
                    tr["roll_initial"] if idx == 0 else tr["roll_nth"].format(n=idx)
                )

                roll_gold_html = render_coins(
                    roll["gold_start"], roll["max_gold_start"], label=tr["gold_at_roll"]
                )
                if (
                    roll["gold_end"] != roll["gold_start"]
                    or roll["max_gold_end"] != roll["max_gold_start"]
                ):
                    roll_gold_html += (
                        "<span class='gold-arrow'>→</span>"
                        + render_coins(roll["gold_end"], roll["max_gold_end"], label=tr["gold_after_action"])
                    )

                roll_buff_html = render_tavern_buffs(
                    roll.get("tavern_buff_start"), roll.get("tavern_buff_end")
                )
                html_parts.append("<div class='roll-block'>")
                html_parts.append(
                    f"<div class='roll-header'>"
                    f"<span class='roll-title-group'><span>{roll_label}</span>{roll_buff_html}</span>"
                    f"<span class='roll-gold-bar'>{roll_gold_html}</span>"
                    f"</div>"
                )
                html_parts.append("<div class='roll-content'>")

                html_parts.append("<div class='sub-group'>")
                html_parts.append(f"<div class='sub-label'>{html.escape(tr['shop_lineup'])}</div>")
                html_parts.append("<div class='card-row'>")

                for cid in roll["carried_over"]:
                    html_parts.append(
                        f"<div class='card-item frozen'>"
                        f"<span class='badge badge-freeze'>{html.escape(tr['badge_frozen'])}</span>"
                        f"{build_img_tag(cid)}"
                        f"</div>"
                    )

                for cid in roll["offered"]:
                    html_parts.append(
                        f"<div class='card-item'>"
                        f"{build_img_tag(cid)}"
                        f"</div>"
                    )

                html_parts.append("</div></div>")

                html_parts.append("<div class='sub-group'>")
                html_parts.append(f"<div class='sub-label'>{html.escape(tr['bought_in_roll'])}</div>")
                html_parts.append("<div class='card-row'>")
                if roll["bought"]:
                    for cid in roll["bought"]:
                        html_parts.append(
                            f"<div class='card-item bought'>"
                            f"<span class='badge badge-buy'>{html.escape(tr['badge_bought'])}</span>"
                            f"{build_img_tag(cid)}"
                            f"</div>"
                        )
                else:
                    html_parts.append(f"<span class='empty-note'>{html.escape(tr['no_purchases'])}</span>")
                html_parts.append("</div></div>")

                html_parts.append("</div></div>")

                # このロール中に行われた「悪夢の恵み」・発見イベントを時系列順に表示
                if idx in choice_events_by_roll:
                    rendered_choice_rolls.add(idx)
                    for ev_kind, ev_obj in choice_events_by_roll[idx]:
                        if ev_kind == "dg":
                            append_dark_gift_block(ev_obj)
                        else:
                            append_discover_block(ev_obj)

            # ロールに紐づかなかった発見イベントがあればここで表示
            for r_idx, ev_list in sorted(choice_events_by_roll.items()):
                if r_idx not in rendered_choice_rolls:
                    for ev_kind, ev_obj in ev_list:
                        if ev_kind == "dg":
                            append_dark_gift_block(ev_obj)
                        else:
                            append_discover_block(ev_obj)

            # ターン終了時の自分のヒーロー情報・ヒーローパワー・盤面・手札を準備
            end_gold_html = render_coins(
                t_data["gold_end"], t_data["max_gold_end"], label=tr["gold_end_label"]
            )
            hero_powers = t_data.get("hero_powers_end", [])
            cur_hp_keys = tuple(
                (resolve_card_name(hp["card_id"]) if hp.get("card_id") else "")
                or hp.get("name")
                or hp.get("card_id", "")
                for hp in hero_powers
            )
            hp_changed = bool(prev_hp_keys is not None and cur_hp_keys and cur_hp_keys != prev_hp_keys)
            if cur_hp_keys:
                prev_hp_keys = cur_hp_keys
            board = t_data["board_end"]
            hand = t_data["hand_end"]

            def render_hero_power_inline(hp_list, changed=False):
                if not hp_list:
                    return ""
                boxes = []
                for hp in hp_list:
                    hp_cid = hp["card_id"]
                    hp_info = resolve_card_entry(hp_cid)
                    hp_name = (
                        (hp_info["name"] if hp_info and hp_info.get("name") else "")
                        or hp.get("name")
                        or hp_cid
                    )
                    hp_cost = hp.get("cost")
                    if hp_cost is None and hp_info is not None:
                        hp_cost = hp_info.get("cost")
                    hp_text = hp_info.get("text", "") if hp_info else ""
                    box_cls = "hp-inline-box hp-inline-changed" if changed else "hp-inline-box"
                    cost_html = f"<span class='hp-cost-pill'>{hp_cost}G</span>" if hp_cost is not None else ""
                    changed_html = (
                        f"<span class='hp-changed-pill'>{html.escape(tr['hp_changed_badge'])}</span>"
                        if changed
                        else ""
                    )
                    desc_html = (
                        f"<div class='hp-inline-desc'>{html.escape(hp_text)}</div>"
                        if hp_text
                        else ""
                    )
                    thumb_html = build_img_tag(
                        hp_cid,
                        css_class="hp-inline-thumb zoomable-img",
                        alt=hp_name,
                    )
                    boxes.append(
                        f"<div class='{box_cls}'>"
                        f"{thumb_html}"
                        f"<div class='hp-inline-meta'>"
                        f"<div class='hp-inline-top'>"
                        f"<span class='hp-inline-label'>{html.escape(tr['hp_inline_label'])}</span>"
                        f"{cost_html}"
                        f"<span class='hp-inline-name'>{html.escape(hp_name)}</span>"
                        f"{changed_html}"
                        f"</div>"
                        f"{desc_html}"
                        f"</div></div>"
                    )
                return f"<div class='hp-inline-list'>{''.join(boxes)}</div>"

            def render_hero_summary_card(
                hero_entry,
                hp_list,
                is_me=False,
                changed=False,
                extra_top_html="",
                is_ghost=False,
            ):
                if not hero_entry and not hp_list:
                    return ""
                card_cls = "my-summary-card" if is_me else "opp-summary-card"
                thumb_cls = "my-hero-thumb zoomable-img" if is_me else "opp-hero-thumb zoomable-img"
                side_badge = (
                    f"<span class='side-tag side-tag-me'>{html.escape(tr['side_me'])}</span>"
                    if is_me
                    else f"<span class='side-tag side-tag-opp'>{html.escape(tr['side_opp'])}</span>"
                )
                h_name = (
                    html.escape(resolve_hero_name(hero_entry))
                    if hero_entry
                    else html.escape(tr["fallback_me"] if is_me else tr["fallback_opp"])
                )
                h_img = (
                    build_img_tag(
                        hero_entry["card_id"],
                        css_class=thumb_cls,
                        alt=resolve_hero_name(hero_entry),
                        is_hero=True,
                    )
                    if hero_entry and hero_entry.get("card_id")
                    else ""
                )
                meta_chips = []
                if is_ghost:
                    meta_chips.append(f"<span class='opp-meta-chip'>{html.escape(tr['ghost'])}</span>")
                if hero_entry:
                    if hero_entry.get("place"):
                        place_txt = format_place(hero_entry["place"], lang)
                        meta_chips.append(
                            f"<span class='opp-meta-chip'>{html.escape(tr['chip_place'].format(place=place_txt))}</span>"
                        )
                    if "tier_start" in hero_entry and "tier_end" in hero_entry:
                        t_up = hero_entry["tier_end"] > hero_entry["tier_start"]
                        t_cls = "opp-meta-chip opp-tier-up" if t_up else "opp-meta-chip"
                        up_s = " UP" if t_up else ""
                        tier_chip_txt = tr["chip_tier"].format(
                            start=hero_entry["tier_start"],
                            end=hero_entry["tier_end"],
                            up=up_s,
                        )
                        meta_chips.append(f"<span class='{t_cls}'>{html.escape(tier_chip_txt)}</span>")
                    if "hp" in hero_entry and hero_entry["hp"] is not None:
                        life_span = render_life_span(hero_entry["hp"], hero_entry.get("armor", 0))
                        meta_chips.append(
                            f"<span class='opp-meta-chip'>{tr['chip_hp'].format(life=life_span)}</span>"
                        )
                    if "triples" in hero_entry:
                        meta_chips.append(
                            f"<span class='opp-meta-chip'>{html.escape(tr['chip_triples'].format(n=hero_entry['triples']))}</span>"
                        )
                if extra_top_html:
                    meta_chips.append(extra_top_html)

                tr_chips = ""
                if hero_entry:
                    tr_chips = (
                        render_trinket_chip(hero_entry.get("trinket1", 0), tr["trinket_lesser"])
                        + render_trinket_chip(hero_entry.get("trinket2", 0), tr["trinket_greater"])
                    )
                tr_html = f"<div class='trinket-row'>{tr_chips}</div>" if tr_chips else ""
                hp_html = render_hero_power_inline(hp_list, changed=changed)

                return (
                    f"<div class='{card_cls}'>"
                    f"{h_img}"
                    f"<div class='opp-summary-info'>"
                    f"<div class='opp-summary-top'>{side_badge}<span>{h_name}</span>{''.join(meta_chips)}</div>"
                    f"{tr_html}"
                    f"</div>"
                    f"{hp_html}"
                    f"</div>"
                )

            def build_my_board_hand_parts():
                parts = [
                    "<div class='combat-my-boards'>",
                    "<div class='sub-group'>",
                    f"<div class='sub-label'>{html.escape(tr['my_board_label'].format(n=len(board)))}</div>",
                    "<div class='card-row'>",
                ]
                if board:
                    for m in board:
                        parts.append(render_minion_card(m))
                else:
                    parts.append(f"<span class='empty-note'>{html.escape(tr['no_minions'])}</span>")
                parts.append("</div></div>")

                parts.append("<div class='sub-group'>")
                parts.append(f"<div class='sub-label'>{html.escape(tr['my_hand_label'].format(n=len(hand)))}</div>")
                parts.append("<div class='card-row'>")
                if hand:
                    for h_card in hand:
                        cls_list = ["card-item"]
                        if h_card["golden"]:
                            cls_list.append("golden")
                        if h_card["dark_gifts"]:
                            cls_list.append("has-dg")
                        stat_html = ""
                        if h_card["card_type"] == "MINION":
                            stat_html = (
                                f"<div class='stat-pill'>"
                                f"<span class='stat-atk'>{h_card['atk']}</span>"
                                f"<span class='stat-hp'>{h_card['health']}</span>"
                                f"</div>"
                            )
                        parts.append(
                            f"<div class='{' '.join(cls_list)}'>"
                            f"{build_img_tag(h_card['card_id'])}"
                            f"{stat_html}"
                            f"{render_dark_gift_box(h_card['dark_gifts'])}"
                            f"</div>"
                        )
                else:
                    parts.append(f"<span class='empty-note'>{html.escape(tr['no_hand'])}</span>")
                parts.append("</div></div>")
                parts.append("</div>")
                return parts

            # 自分のヒーロー情報（リーダーボードの自分行、無ければターン情報から補完）
            lb_list = t_data.get("leaderboard", [])
            my_lb_entry = next((p for p in lb_list if p["is_me"]), None)
            if my_lb_entry:
                my_hero_entry = my_lb_entry
            else:
                my_hp_rec = t_data.get("my_hp_end_recruit") or t_data.get("my_hp_start")
                my_hero_entry = {
                    "card_id": game.get("hero_card_id", ""),
                    "name": resolve_card_name(game.get("hero_card_id", "")),
                    "tier_start": t_data["tier_start"],
                    "tier_end": t_data["tier_end"],
                    "hp": my_hp_rec[0] if my_hp_rec else None,
                    "armor": my_hp_rec[1] if my_hp_rec else 0,
                }
            my_hero_summary_html = render_hero_summary_card(
                my_hero_entry,
                hero_powers,
                is_me=True,
                changed=hp_changed,
                extra_top_html=end_gold_html,
            )
            my_board_hand_parts = build_my_board_hand_parts()

            # ロビー全員（自分＋敵7人）のリーダーボード一覧（折りたたみ・戦闘前）
            if lb_list:
                html_parts.append("<details class='lb-details'>")
                html_parts.append(
                    f"<summary>{html.escape(tr['lb_summary'].format(n=len(lb_list)))}</summary>"
                )
                html_parts.append("<div class='lb-table-wrap'><table class='lb-table'>")
                html_parts.append(
                    "<thead><tr>"
                    f"<th>{html.escape(tr['lb_col_place'])}</th>"
                    f"<th>{html.escape(tr['lb_col_hero'])}</th>"
                    f"<th>{html.escape(tr['lb_col_tier'])}</th>"
                    f"<th>{html.escape(tr['lb_col_hp'])}</th>"
                    f"<th>{html.escape(tr['lb_col_triples'])}</th>"
                    f"<th>{html.escape(tr['lb_col_trinkets'])}</th>"
                    "</tr></thead><tbody>"
                )
                for p in lb_list:
                    r_cls = []
                    if p["is_me"]:
                        r_cls.append("lb-row-me")
                    elif p["is_opponent"]:
                        r_cls.append("lb-row-opp")
                    if p["hp"] <= 0:
                        r_cls.append("lb-row-dead")
                    tr_attr = f" class='{' '.join(r_cls)}'" if r_cls else ""
                    p_name = html.escape(resolve_hero_name(p))
                    p_img = build_img_tag(
                        p["card_id"],
                        css_class="lb-hero-img zoomable-img",
                        alt=resolve_hero_name(p),
                        is_hero=True,
                    )
                    role_tag = ""
                    if p["is_me"]:
                        role_tag = f"<span class='lb-tag-me'>{html.escape(tr['lb_tag_me'])}</span>"
                    elif p["is_opponent"]:
                        role_tag = f"<span class='lb-tag-opp'>{html.escape(tr['lb_tag_opp'])}</span>"
                    t_up = p["tier_end"] > p["tier_start"]
                    t_cls = "opp-meta-chip opp-tier-up" if t_up else "opp-meta-chip"
                    up_s = " UP" if t_up else ""
                    tr_html = (
                        render_trinket_chip(p["trinket1"], tr["trinket_lesser"])
                        + render_trinket_chip(p["trinket2"], tr["trinket_greater"])
                    ) or "<span style='color:#6c7586;'>—</span>"
                    place_txt = html.escape(format_place(p["place"], lang))
                    triples_txt = html.escape(tr["lb_triples_val"].format(n=p["triples"]))
                    html_parts.append(
                        f"<tr{tr_attr}>"
                        f"<td><strong>{place_txt}</strong></td>"
                        f"<td><span class='lb-hero-cell'>{p_img}<span>{p_name}</span>{role_tag}</span></td>"
                        f"<td><span class='{t_cls}'>★{p['tier_start']} → ★{p['tier_end']}{up_s}</span></td>"
                        f"<td>{render_life_span(p['hp'], p['armor'])}</td>"
                        f"<td>{triples_txt}</td>"
                        f"<td><div class='trinket-row'>{tr_html}</div></td>"
                        f"</tr>"
                    )
                html_parts.append("</tbody></table></div></details>")

            # 戦闘結果・対戦相手の盤面＆情報（ターン終了時の状況を内包）
            if combat:
                res = combat["result"]
                dmg = combat["damage"]
                if res == "WIN":
                    res_html = f"<span class='combat-res-badge combat-res-win'>{html.escape(tr['combat_win'].format(dmg=dmg))}</span>"
                elif res == "LOSS":
                    res_html = f"<span class='combat-res-badge combat-res-loss'>{html.escape(tr['combat_loss'].format(dmg=dmg))}</span>"
                else:
                    res_html = f"<span class='combat-res-badge combat-res-tie'>{html.escape(tr['combat_tie'])}</span>"

                my_before = combat.get("my_hp_before")
                my_after = combat.get("my_hp_after")
                life_diff_html = ""
                if my_before and my_after:
                    if my_before != my_after:
                        life_diff_html = (
                            f"<span class='life-pill'>"
                            f"<span class='tier-label'>{html.escape(tr['life_label'])}</span>"
                            f"{render_life_span(my_before[0], my_before[1])}"
                            f"<span class='gold-arrow'>→</span>"
                            f"{render_life_span(my_after[0], my_after[1])}"
                            f"</span>"
                        )
                    else:
                        life_diff_html = (
                            f"<span class='life-pill'>"
                            f"<span class='tier-label'>{html.escape(tr['life_label'])}</span>"
                            f"{render_life_span(my_after[0], my_after[1])}"
                            f"</span>"
                        )

                replay_btn_html = ""
                raw_replay = combat.get("replay")
                if raw_replay and raw_replay.get("steps"):
                    loc_replay = localize_combat_replay(raw_replay, game_idx, turn, by_card_id, tr["unknown"])
                    if loc_replay:
                        replay_key = f"{game_idx}-{turn}"
                        combat_replays_map[replay_key] = loc_replay
                        atk_cnt = sum(1 for s in loc_replay["steps"] if s.get("kind") == "attack")
                        btn_lbl = (
                            tr["replay_btn"].format(n=atk_cnt)
                            if atk_cnt > 0
                            else tr["replay_btn_no_atk"]
                        )
                        replay_btn_html = (
                            f"<button class='replay-open-btn' data-replay-key='{html.escape(replay_key)}' type='button'>"
                            f"{html.escape(btn_lbl)}</button>"
                        )

                html_parts.append("<div class='combat-block'>")
                html_parts.append(
                    f"<div class='combat-header'>"
                    f"<span>{html.escape(tr['combat_header'])}</span>"
                    f"<span class='roll-gold-bar'>{replay_btn_html}{res_html}{life_diff_html}</span>"
                    f"</div>"
                )

                opp_h = combat.get("opp_hero")
                opp_hp_list = combat.get("opp_hero_powers", [])
                opp_summary_html = render_hero_summary_card(
                    opp_h,
                    opp_hp_list,
                    is_me=False,
                    is_ghost=combat.get("opp_is_ghost", False),
                )
                if opp_summary_html:
                    html_parts.append(opp_summary_html)

                opp_board = combat.get("opp_board", [])
                html_parts.append("<div class='sub-group'>")
                html_parts.append(
                    f"<div class='sub-label'>{html.escape(tr['opp_board_label'].format(n=len(opp_board)))}</div>"
                )
                html_parts.append("<div class='card-row'>")
                if opp_board:
                    for om in opp_board:
                        html_parts.append(render_minion_card(om))
                else:
                    html_parts.append(f"<span class='empty-note'>{html.escape(tr['no_minions'])}</span>")
                html_parts.append("</div></div>")

                html_parts.append("<hr class='combat-divider'>")
                if my_hero_summary_html:
                    html_parts.append(my_hero_summary_html)
                html_parts.extend(my_board_hand_parts)
                html_parts.append("</div>")
            else:
                html_parts.append("<div class='end-turn-block'>")
                html_parts.append(
                    f"<div class='end-turn-header'><span>{html.escape(tr['end_turn_header'])}</span></div>"
                )
                if my_hero_summary_html:
                    html_parts.append(my_hero_summary_html)
                html_parts.extend(my_board_hand_parts)
                html_parts.append("</div>")

            html_parts.append("</div>")

    # このレポートに登場した CardID の日本語名・効果テキスト辞書を非表示 JSON として埋め込む
    catalog_entries = build_catalog_entries(used_card_ids, card_catalog)

    catalog_lines = ["{"]
    sorted_items = list(catalog_entries.items())
    for i, (cid, item) in enumerate(sorted_items):
        comma = "," if i < len(sorted_items) - 1 else ""
        line_json = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        catalog_lines.append(f"  {json.dumps(cid, ensure_ascii=False)}: {line_json}{comma}")
    catalog_lines.append("}")
    safe_catalog_json = "\n".join(catalog_lines).replace("</", "<\\/")

    html_parts.extend([
        "<div id='card-modal' class='card-modal' role='dialog' aria-modal='true'>",
        "  <div class='card-modal-inner'>",
        f"    <button id='card-modal-close' class='card-modal-close' type='button' aria-label='{html.escape(tr['modal_close_aria'])}'>&times;</button>",
        "    <img id='card-modal-img' class='card-modal-img' src='' alt=''>",
        "    <div id='card-modal-extra' class='card-modal-extra'></div>",
        f"    <div class='card-modal-hint'>{html.escape(tr['modal_hint'])}</div>",
        "  </div>",
        "</div>",
        "<script id='card-catalog' type='application/json'>",
        safe_catalog_json,
        "</script>",
    ])

    if minion_buffs_map:
        buff_i18n = {
            "base": tr["buff_tooltip_base"],
            "total": tr["buff_tooltip_total"],
            "magnetic": tr["buff_tooltip_magnetic"],
            "section": tr["buff_tooltip_section"],
            "more": tr["buff_tooltip_more"],
        }
        safe_buffs_json = json.dumps(minion_buffs_map, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        safe_buff_i18n_json = json.dumps(buff_i18n, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        html_parts.extend([
            "<div id='buff-tooltip' class='buff-tooltip' role='tooltip' aria-hidden='true'></div>",
            "<script id='minion-buffs' type='application/json'>",
            safe_buffs_json,
            "</script>",
            "<script id='minion-buff-i18n' type='application/json'>",
            safe_buff_i18n_json,
            "</script>",
            "<script>",
            MINION_BUFF_JS,
            "</script>",
        ])

    if combat_replays_map:
        replay_i18n = {
            "unknown": tr["unknown"],
            "tribe_sep": tr["tribe_sep"],
            "is_single_game": is_single_game,
            "kw_taunt": tr["kw_taunt"],
            "kw_ds": tr["kw_ds"],
            "kw_reborn": tr["kw_reborn"],
            "kw_poison": tr["kw_poison"],
            "kw_venom": tr["kw_venom"],
            "kw_wf": tr["kw_wf"],
            "kw_stealth": tr["kw_stealth"],
            "kw_resilient": tr["kw_resilient"],
            "combat_win": tr["combat_win"],
            "combat_loss": tr["combat_loss"],
            "combat_tie": tr["combat_tie"],
            "turn_label": tr["replay_turn_label"],
            "game_turn_label": tr["replay_game_turn_label"],
            "play": tr["replay_play"],
            "pause": tr["replay_pause"],
            "steps_count": tr["replay_steps_count"],
            "opp_hero": tr["replay_opp_hero"],
            "my_hero": tr["replay_my_hero"],
            "empty_board": tr["replay_empty_board"],
            "phase_before": tr["replay_phase_before"],
            "phase_after": tr["replay_phase_after"],
            "effect_before": tr["replay_effect_before"],
            "effect_after": tr["replay_effect_after"],
            "tag_start": tr["replay_tag_start"],
            "tag_soc": tr["replay_tag_soc"],
            "tag_end": tr["replay_tag_end"],
            "tag_me": tr["replay_tag_me"],
            "tag_opp": tr["replay_tag_opp"],
            "tag_avenge": tr["replay_tag_avenge"],
            "tag_deathrattle": tr["replay_tag_deathrattle"],
            "tag_effect": tr["replay_tag_effect"],
            "msg_start": tr["replay_msg_start"],
            "msg_soc": tr["replay_msg_soc"],
            "msg_win": tr["replay_msg_win"],
            "msg_loss": tr["replay_msg_loss"],
            "shield_pop": tr["replay_shield_pop"],
            "shield_pop_log": tr["replay_shield_pop_log"],
            "multi_hit": tr["replay_multi_hit"],
            "float_avenge": tr["replay_float_avenge"],
            "float_deathrattle": tr["replay_float_deathrattle"],
            "float_effect": tr["replay_float_effect"],
            "targets_count": tr["replay_targets_count"],
            "effect_dmg_log": tr["replay_effect_dmg_log"],
            "dead": tr["replay_dead"],
            "summon": tr["replay_summon"],
            "summon_log": tr["replay_summon_log"],
        }
        safe_replays_json = json.dumps(combat_replays_map, ensure_ascii=False, separators=(",", ":")).replace("</", "<\/")
        safe_replay_i18n_json = json.dumps(replay_i18n, ensure_ascii=False, separators=(",", ":")).replace("</", "<\/")
        html_parts.extend([
            f"<div id='combat-replay-modal' class='replay-modal' role='dialog' aria-modal='true' aria-label='{html.escape(tr['replay_modal_aria'])}'>",
            "  <div class='replay-dialog'>",
            "    <div class='replay-topbar'>",
            "      <div class='replay-title-group'>",
            "        <div class='replay-turn-nav'>",
            f"          <button id='rp-prev-turn' class='replay-nav-btn' type='button'>{html.escape(tr['replay_prev_turn'])}</button>",
            "          <span id='rp-turn-label' class='replay-turn-label'></span>",
            f"          <button id='rp-next-turn' class='replay-nav-btn' type='button'>{html.escape(tr['replay_next_turn'])}</button>",
            "        </div>",
            "        <span id='rp-result-badge'></span>",
            "      </div>",
            "      <div style='display:flex;align-items:center;gap:10px;'>",
            f"        <span style='font-size:0.74rem;color:#8e9ab5;'>{html.escape(tr['replay_shortcuts'])}</span>",
            f"        <button id='rp-close' class='replay-close-btn' type='button' aria-label='{html.escape(tr['modal_close_aria'])}'>&times;</button>",
            "      </div>",
            "    </div>",
            "    <div class='replay-body'>",
            "      <div class='replay-stage-col'>",
            "        <div id='rp-arena' class='replay-arena'>",
            "          <svg id='rp-svg' class='replay-svg-layer'></svg>",
            "          <div id='rp-opp-hero' class='replay-hero-strip'></div>",
            "          <div id='rp-opp-board' class='replay-board-row'></div>",
            "          <div class='replay-center-bar'>",
            "            <div id='rp-action-text' class='replay-action-text'></div>",
            "            <div class='replay-phase-tools'>",
            f"              <button id='rp-phase-before' class='replay-mini-btn' type='button' style='display:none;'>{html.escape(tr['replay_phase_before'])}</button>",
            f"              <button id='rp-phase-after' class='replay-mini-btn' type='button' style='display:none;'>{html.escape(tr['replay_phase_after'])}</button>",
            f"              <button id='rp-replay-step' class='replay-mini-btn' type='button' style='display:none;'>{html.escape(tr['replay_again'])}</button>",
            "            </div>",
            "          </div>",
            "          <div id='rp-my-board' class='replay-board-row'></div>",
            "          <div id='rp-my-hero' class='replay-hero-strip'></div>",
            "        </div>",
            "        <div class='replay-controls'>",
            "          <div class='replay-btn-group'>",
            f"            <button id='rp-first' class='replay-ctrl-btn' type='button' title='{html.escape(tr['replay_first'])}'>⏮</button>",
            f"            <button id='rp-prev' class='replay-ctrl-btn' type='button' title='{html.escape(tr['replay_prev'])}'>◀</button>",
            f"            <button id='rp-play' class='replay-ctrl-btn primary' type='button'>{html.escape(tr['replay_play'])}</button>",
            f"            <button id='rp-next' class='replay-ctrl-btn' type='button' title='{html.escape(tr['replay_next'])}'>▶</button>",
            f"            <button id='rp-last' class='replay-ctrl-btn' type='button' title='{html.escape(tr['replay_last'])}'>⏭</button>",
            "          </div>",
            "          <div class='replay-scrubber-wrap'>",
            "            <input id='rp-scrubber' class='replay-scrubber' type='range' min='0' max='0' value='0'>",
            "            <span id='rp-counter' class='replay-step-counter'>0 / 0</span>",
            "          </div>",
            "          <div class='replay-speed-group'>",
            "            <button class='replay-speed-btn' data-speed='0.5' type='button'>0.5x</button>",
            "            <button class='replay-speed-btn active' data-speed='1' type='button'>1x</button>",
            "            <button class='replay-speed-btn' data-speed='1.5' type='button'>1.5x</button>",
            "            <button class='replay-speed-btn' data-speed='2.5' type='button'>2.5x</button>",
            "          </div>",
            "        </div>",
            "      </div>",
            "      <div class='replay-log-col'>",
            "        <div class='replay-log-head'>",
            f"          <span>{html.escape(tr['replay_log_head'])}</span>",
            "          <span id='rp-log-count' style='color:#8f9cb8;font-weight:500;'></span>",
            "        </div>",
            "        <div id='rp-log-list' class='replay-log-list'></div>",
            "      </div>",
            "    </div>",
            "  </div>",
            "</div>",
            "<script id='combat-replays' type='application/json'>",
            safe_replays_json,
            "</script>",
            "<script id='combat-replay-i18n' type='application/json'>",
            safe_replay_i18n_json,
            "</script>",
            "<script>",
            COMBAT_REPLAY_JS,
            "</script>",
        ])

    html_parts.extend([
        "</body>",
        "</html>",
    ])

    ensure_parent_dir(output_path)

    local_card_refs = {}
    local_art_refs = {}
    if use_local_images:
        replay_art_cids = _collect_replay_art_cids(combat_replays_map)
        out_dir = os.path.dirname(os.path.abspath(output_path))
        output_img_dir = os.path.join(out_dir, HTML_LOCAL_IMAGE_DIRNAME)
        local_card_refs, local_art_refs = sync_card_image_cache(
            requested_images,
            art_card_ids=replay_art_cids,
            lang=lang,
            cache_dir=image_cache_dir,
            refresh_cache=refresh_cache,
            offline=offline,
            refreshed_keys=refreshed_image_keys,
            output_image_dir=output_img_dir,
            output_rel_prefix=HTML_LOCAL_IMAGE_DIRNAME,
        )

    def _replace_img_src(match):
        is_hero = match.group(1) == "1"
        cid = match.group(2)
        local_ref = local_card_refs.get((cid, is_hero))
        if local_ref:
            return html.escape(local_ref)
        safe_cid = html.escape(cid)
        return f"{render_base}/{safe_cid}.png" if is_hero else f"{bgs_base}/{safe_cid}.png"

    safe_local_art_json = json.dumps(local_art_refs, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    full_html = "\n".join(html_parts)
    full_html = full_html.replace("\x00BG_LOCAL_ART_MAP\x00", safe_local_art_json, 1)
    full_html = re.sub(r"\x00BG_IMG_SRC:([01]):([^\x00]+)\x00", _replace_img_src, full_html)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(full_html)


RELATED_CARD_INCLUDE_TYPES = {
    "BATTLEGROUND_SPELL",
    "SPELL",
    "HERO_POWER",
    "BATTLEGROUND_TRINKET",
    "MINION",
}


def _should_include_related_card(rel_info):
    """battlegroundsRelatedCard から辿った派生カードを辞書に含めるか判定する"""
    if not rel_info or not rel_info.get("id"):
        return False
    ctype = rel_info.get("type", "")
    if ctype not in RELATED_CARD_INCLUDE_TYPES:
        return False
    # 効果テキストのないバニラトークンミニオンは本体テキストで十分なため除外
    if ctype == "MINION" and not rel_info.get("text"):
        return False
    return True


def _resolve_related_dbf_id(cid, info, by_card_id):
    """カードエントリ（およびゴールデン時の基底カード）から関連カード dbfId を解決する"""
    rel_dbf = info.get("related_card_dbf_id")
    if rel_dbf is None and cid.endswith("_G"):
        base_info = by_card_id.get(cid[:-2])
        if base_info:
            rel_dbf = base_info.get("related_card_dbf_id")
    return safe_int_or_none(rel_dbf) if rel_dbf is not None else None


def _expand_related_card_ids(used_card_ids, by_card_id, by_dbf_id, max_depth=3):
    """登場カードから battlegroundsRelatedCard を辿り、派生呪文・効果付きトークン等を補完する"""
    expanded = set(used_card_ids)
    queue = [(cid, 0) for cid in sorted(used_card_ids)]
    idx = 0
    while idx < len(queue):
        cid, depth = queue[idx]
        idx += 1
        if depth >= max_depth:
            continue
        info = lookup_card_entry(cid, by_card_id)
        if not info:
            continue

        candidate_dbfs = []
        rel_dbf = _resolve_related_dbf_id(cid, info, by_card_id)
        if rel_dbf is not None:
            candidate_dbfs.append(rel_dbf)

        # ヒーローの初期ヒロパが変身先ヒロパ等を参照している場合も辿る
        hp_dbf = info.get("hero_power_dbf_id")
        if hp_dbf is not None:
            hp_dbf_int = safe_int_or_none(hp_dbf)
            hp_info = by_dbf_id.get(hp_dbf_int) if hp_dbf_int is not None else None
            if hp_info:
                hp_rel_dbf = safe_int_or_none(hp_info.get("related_card_dbf_id"))
                if hp_rel_dbf is not None:
                    candidate_dbfs.append(hp_rel_dbf)

        for target_dbf in candidate_dbfs:
            rel_info = by_dbf_id.get(target_dbf)
            if not _should_include_related_card(rel_info):
                continue
            rel_cid = rel_info["id"]
            if rel_cid not in expanded:
                expanded.add(rel_cid)
                queue.append((rel_cid, depth + 1))
    return expanded


def build_catalog_entries(used_card_ids, card_catalog):
    """登場した CardID（および参照される派生呪文・関連カード）の辞書を構築する"""
    by_card_id = card_catalog.get("by_card_id", {})
    by_dbf_id = card_catalog.get("by_dbf_id", {})
    expanded_card_ids = _expand_related_card_ids(used_card_ids, by_card_id, by_dbf_id)
    catalog_entries = {}
    for cid in sorted(expanded_card_ids):
        direct = by_card_id.get(cid)
        info = direct or lookup_card_entry(cid, by_card_id)
        if not info:
            continue
        item = {"name": info["name"]}
        if cid.endswith("_G") and direct is None:
            item["golden"] = True
        if info.get("type"):
            item["type"] = info["type"]
        if info.get("tier") is not None:
            item["tier"] = info["tier"]
        if info.get("cost") is not None and info.get("type") != "MINION":
            item["cost"] = info["cost"]
        if info.get("tribes"):
            item["tribes"] = info["tribes"]
        if info.get("type") == "MINION":
            if info.get("atk") is not None:
                item["atk"] = info["atk"]
            if info.get("hp") is not None:
                item["hp"] = info["hp"]
        if info.get("text"):
            item["text"] = info["text"]
        hp_dbf = info.get("hero_power_dbf_id")
        if hp_dbf is not None:
            hp_dbf_int = safe_int_or_none(hp_dbf)
            hp_info = by_dbf_id.get(hp_dbf_int) if hp_dbf_int is not None else None
            if hp_info:
                hp_obj = {"id": hp_info["id"], "name": hp_info["name"]}
                if hp_info.get("cost") is not None:
                    hp_obj["cost"] = hp_info["cost"]
                if hp_info.get("text"):
                    hp_obj["text"] = hp_info["text"]
                item["hero_power"] = hp_obj
        catalog_entries[cid] = item
    return catalog_entries


def generate_ai_text(games, output_path, card_catalog=None, game_numbers=None, lang="ja"):
    """HTMLと同等の情報をCSS/タグなしで超軽量にまとめたAI分析用Markdownを出力する"""
    lang = normalize_lang(lang)
    tr = I18N[lang]
    tribe_labels = BG_TRIBE_LABELS_BY_LANG[lang]
    discover_source_labels = DISCOVER_SOURCE_LABELS_BY_LANG[lang]
    if card_catalog is None:
        card_catalog = fetch_card_catalog(lang=lang)
    if game_numbers is None:
        game_numbers = list(range(1, len(games) + 1))

    dark_gift_db = card_catalog.get("dark_gifts", {})
    by_dbf_id = card_catalog.get("by_dbf_id", {})
    by_card_id = card_catalog.get("by_card_id", {})
    used_card_ids = set()
    used_dg_ids = set()

    def use_card(cid):
        if cid:
            used_card_ids.add(cid)
        return cid

    def resolve_name(cid):
        if not cid:
            return tr["unknown"]
        use_card(cid)
        return lookup_card_name(cid, by_card_id)

    def resolve_hero(entry):
        return lookup_hero_name(entry, by_card_id, tr["unknown"], used_card_ids=used_card_ids)

    def resolve_trinket(dbf_id, slot_label):
        if not dbf_id:
            return ""
        dbf_int = safe_int_or_none(dbf_id)
        info = by_dbf_id.get(dbf_int) if dbf_int is not None else None
        if info:
            use_card(info["id"])
            return f"{slot_label}:{info['name']}"
        return f"{slot_label}:ID{dbf_id}"

    def fmt_life(hp, armor):
        if hp is None:
            return "?"
        if hp <= 0:
            return tr["ai_dead"]
        return f"{hp}+{armor}" if armor and armor > 0 else str(hp)

    def fmt_gold(gold, max_gold):
        if gold is None:
            return "?"
        return f"{gold}/{max_gold}" if max_gold is not None else str(gold)

    def fmt_dg_names(dg_ids, with_desc=False):
        if not dg_ids:
            return ""
        parts = []
        seen = set()
        for dg_cid in dg_ids:
            used_dg_ids.add(dg_cid)
            name, desc = dark_gift_db.get(dg_cid, (dg_cid, ""))
            if (name, desc) in seen:
                continue
            seen.add((name, desc))
            if with_desc and desc:
                parts.append(f"✦{name}: {desc}")
            else:
                parts.append(f"✦{name}")
        return " / ".join(parts)

    def fmt_minion(m, idx=None):
        prefix = f"{idx}." if idx is not None else ""
        gold_tag = tr["ai_gold_tag"] if m.get("golden") else ""
        name = resolve_name(m["card_id"])
        kws = []
        if m.get("taunt"):
            kws.append(tr["kw_taunt"])
        if m.get("divine_shield"):
            kws.append(tr["kw_ds"])
        if m.get("reborn"):
            kws.append(tr["kw_reborn"])
        if m.get("poisonous"):
            kws.append(tr["kw_poison"])
        if m.get("venomous"):
            kws.append(tr["kw_venom"])
        if m.get("windfury"):
            kws.append(tr["kw_wf"])
        if m.get("resilient"):
            kws.append(tr["kw_resilient"])
        kw_s = f"[{'/'.join(kws)}]" if kws else ""
        dg_s = fmt_dg_names(m.get("dark_gifts", []), with_desc=False)
        dg_part = f"{{{dg_s}}}" if dg_s else ""
        return f"{prefix}{gold_tag}{name}({m['atk']}/{m['health']}){kw_s}{dg_part}"

    def fmt_hand_card(h_card):
        gold_tag = tr["ai_gold_tag"] if h_card.get("golden") else ""
        name = resolve_name(h_card["card_id"])
        stat_s = f"({h_card['atk']}/{h_card['health']})" if h_card.get("card_type") == "MINION" else ""
        dg_s = fmt_dg_names(h_card.get("dark_gifts", []), with_desc=False)
        dg_part = f"{{{dg_s}}}" if dg_s else ""
        return f"{gold_tag}{name}{stat_s}{dg_part}"

    def fmt_trinkets(entry):
        items = [
            resolve_trinket(entry.get("trinket1", 0), tr["trinket_lesser"]),
            resolve_trinket(entry.get("trinket2", 0), tr["trinket_greater"]),
        ]
        items = [x for x in items if x]
        return ", ".join(items)

    lines = [tr["ai_doc_title"], ""]

    for game_idx, game in zip(game_numbers, games):
        sorted_turns = sorted(game["turns"].keys())
        max_tier = max((game["turns"][t]["tier_end"] for t in sorted_turns), default=1)
        hero_name = resolve_name(game["hero_card_id"]) if game.get("hero_card_id") else tr["unknown"]
        place = game.get("final_place")
        if place is not None:
            suffix = "" if game.get("game_completed", False) else tr["place_incomplete_suffix"]
            place_str = tr["ai_place_known"].format(
                place=format_place(place, lang), suffix=suffix
            )
        else:
            place_str = tr["ai_place_unknown"]

        lines.append(
            tr["ai_game_header"].format(
                game_idx=game_idx,
                hero=hero_name,
                place=place_str,
                turns=len(sorted_turns),
                max_tier=max_tier,
            )
        )

        # 種族プール / BAN
        if game["active_tribes"] or game["banned_tribes"]:
            active_cnt = len(game["active_tribes"])
            is_complete = active_cnt >= 5
            active_lbl = (
                tr["ai_active_tribes_complete"].format(cnt=active_cnt)
                if is_complete
                else tr["ai_active_tribes_partial"].format(cnt=active_cnt)
            )
            ban_lbl = (
                tr["ai_banned_tribes_complete"].format(cnt=len(game["banned_tribes"]))
                if is_complete
                else tr["ai_banned_tribes_partial"].format(cnt=len(game["banned_tribes"]))
            )
            active_str = (
                tr["tribe_sep"].join(tribe_labels.get(t, t) for t in game["active_tribes"])
                or tr["none"]
            )
            ban_str = (
                tr["tribe_sep"].join(tribe_labels.get(t, t) for t in game["banned_tribes"])
                or tr["none"]
            )
            lines.append(
                tr["ai_tribes_line"].format(
                    active_lbl=active_lbl,
                    active_str=active_str,
                    ban_lbl=ban_lbl,
                    ban_str=ban_str,
                )
            )

        # 開始時ヒーロー選択肢
        if game["hero_choices"]:
            ordered_heroes = sorted(game["hero_choices"], key=lambda h: (h["locked"], not h["chosen"]))
            choice_parts = []
            for h_opt in ordered_heroes:
                tag = (
                    tr["ai_chosen_tag"]
                    if h_opt["chosen"]
                    else (tr["ai_locked_tag"] if h_opt["locked"] else "")
                )
                final_cid = h_opt["final_card_id"]
                final_s = f"{tag}{resolve_name(final_cid)}({final_cid})"
                hist = h_opt["history"]
                if len(hist) > 1:
                    prev_s = "→".join(f"{resolve_name(pc)}({pc})" for pc in hist[:-1])
                    final_s = f"{final_s}{tr['ai_hero_rerolled_from'].format(prev=prev_s)}"
                choice_parts.append(final_s)
            lines.append(tr["ai_hero_choices_line"].format(choices=" | ".join(choice_parts)))

        lines.append("")

        prev_hp_keys = None
        for turn in sorted_turns:
            t_data = game["turns"][turn]
            rolls = t_data["rolls"]
            reroll_cnt = max(0, len(rolls) - 1)
            up_cost = (
                tr["ai_up_cost"].format(cost=t_data["upgrade_cost_start"])
                if t_data["upgrade_cost_start"] is not None
                else tr["ai_up_cost_max"]
            )
            tier_up_mark = " UP" if t_data["tier_end"] > t_data["tier_start"] else ""
            start_gold_s = fmt_gold(t_data["gold_start"], t_data["max_gold_start"])

            combat = t_data.get("combat")
            hp_for_header = (
                t_data.get("my_hp_start")
                or (combat.get("my_hp_before") if combat else None)
                or t_data.get("my_hp_end_recruit")
            )
            life_s = fmt_life(hp_for_header[0], hp_for_header[1]) if hp_for_header else "?"

            opp_entry = next((p for p in t_data.get("leaderboard", []) if p["is_opponent"]), None)
            if opp_entry:
                opp_hdr = f"VS {resolve_hero(opp_entry)}(★{opp_entry['tier_start']}→★{opp_entry['tier_end']})"
            else:
                opp_hdr = f"VS {tr['unknown']}"

            lines.append(
                tr["ai_turn_header"].format(
                    turn=turn,
                    t_start=t_data["tier_start"],
                    t_end=t_data["tier_end"],
                    up_mark=tier_up_mark,
                    up_cost=up_cost,
                    gold=start_gold_s,
                    life=life_s,
                    opp=opp_hdr,
                    rerolls=reroll_cnt,
                )
            )

            choice_events_by_roll = group_choice_events_by_roll(t_data)

            def resolve_discover_source_ai(disc_ev):
                return lookup_discover_source(
                    disc_ev,
                    discover_source_labels,
                    by_card_id,
                    tr["discover_default"],
                    used_card_ids=used_card_ids,
                )

            def append_dg_line(dg_ev):
                r_idx = dg_ev["roll_index"]
                timing = (
                    tr["ai_timing_before_reroll"]
                    if r_idx == 0
                    else tr["ai_timing_after_reroll"].format(n=r_idx)
                )
                gold_s = fmt_gold(dg_ev["gold"], dg_ev["max_gold"])
                chosen_set = set(
                    dg_ev.get("chosen_eids")
                    or ([dg_ev["chosen_eid"]] if dg_ev.get("chosen_eid") else [])
                )
                opt_parts = []
                for opt in dg_ev["options"]:
                    chosen_tag = tr["ai_chosen_tag"] if opt["eid"] in chosen_set else ""
                    gold_tag = tr["ai_gold_tag"] if opt.get("golden") else ""
                    c_name = resolve_name(opt["card_id"])
                    dg_desc = fmt_dg_names(opt.get("dark_gifts", []), with_desc=True)
                    dg_part = f"({dg_desc})" if dg_desc else ""
                    opt_parts.append(f"{chosen_tag}{gold_tag}{c_name}{dg_part}")
                lines.append(
                    tr["ai_dg_line"].format(
                        timing=timing, gold=gold_s, opts=" | ".join(opt_parts)
                    )
                )

            def append_discover_line(disc_ev):
                r_idx = disc_ev["roll_index"]
                timing = (
                    tr["ai_timing_before_reroll"]
                    if r_idx == 0
                    else tr["ai_timing_after_reroll"].format(n=r_idx)
                )
                gold_s = fmt_gold(disc_ev["gold"], disc_ev["max_gold"])
                src_label = resolve_discover_source_ai(disc_ev)
                chosen_set = set(
                    disc_ev.get("chosen_eids")
                    or ([disc_ev["chosen_eid"]] if disc_ev.get("chosen_eid") else [])
                )
                opt_parts = []
                for opt in disc_ev["options"]:
                    chosen_tag = tr["ai_chosen_tag"] if opt["eid"] in chosen_set else ""
                    gold_tag = tr["ai_gold_tag"] if opt.get("golden") else ""
                    opt_cid = opt.get("card_id", "")
                    c_name = resolve_name(opt_cid) if opt_cid else (opt.get("name") or tr["unknown"])
                    if opt_cid and c_name == opt_cid and opt.get("name"):
                        c_name = opt["name"]
                    dg_desc = fmt_dg_names(opt.get("dark_gifts", []), with_desc=True)
                    dg_part = f"({dg_desc})" if dg_desc else ""
                    opt_parts.append(f"{chosen_tag}{gold_tag}{c_name}{dg_part}")
                lines.append(
                    tr["ai_discover_line"].format(
                        src=src_label, timing=timing, gold=gold_s, opts=" | ".join(opt_parts)
                    )
                )

            rendered_choice_rolls = set()
            for roll in rolls:
                idx = roll["roll_index"]
                r_lbl = tr["ai_roll_initial"] if idx == 0 else f"R{idx}"
                g_start = fmt_gold(roll["gold_start"], roll["max_gold_start"])
                g_end = fmt_gold(roll["gold_end"], roll["max_gold_end"])
                g_part = f"{g_start}→{g_end}" if g_end != g_start else g_start

                shop_items = [
                    f"{tr['ai_frozen_tag']}{resolve_name(cid)}" for cid in roll["carried_over"]
                ]
                shop_items.extend(resolve_name(cid) for cid in roll["offered"])
                shop_str = ", ".join(shop_items) if shop_items else tr["none"]
                bought_str = (
                    ", ".join(resolve_name(cid) for cid in roll["bought"])
                    if roll["bought"]
                    else tr["none"]
                )
                lines.append(
                    tr["ai_roll_line"].format(
                        r_lbl=r_lbl, gold=g_part, shop=shop_str, bought=bought_str
                    )
                )

                if idx in choice_events_by_roll:
                    rendered_choice_rolls.add(idx)
                    for ev_kind, ev_obj in choice_events_by_roll[idx]:
                        if ev_kind == "dg":
                            append_dg_line(ev_obj)
                        else:
                            append_discover_line(ev_obj)

            for r_idx, ev_list in sorted(choice_events_by_roll.items()):
                if r_idx not in rendered_choice_rolls:
                    for ev_kind, ev_obj in ev_list:
                        if ev_kind == "dg":
                            append_dg_line(ev_obj)
                        else:
                            append_discover_line(ev_obj)

            # ターン終了時の自分のヒーローパワー・盤面・手札文字列を準備
            end_gold_s = fmt_gold(t_data["gold_end"], t_data["max_gold_end"])
            hero_powers = t_data.get("hero_powers_end", [])
            hp_parts = []
            cur_hp_keys = []
            for hp in hero_powers:
                hp_cid = hp["card_id"]
                hp_name = resolve_name(hp_cid) if hp_cid else (hp.get("name") or tr["unknown"])
                if hp_cid and hp_name == hp_cid and hp.get("name"):
                    hp_name = hp["name"]
                cur_hp_keys.append(hp_name or hp_cid)
                hp_info = lookup_card_entry(hp_cid, by_card_id)
                hp_cost = hp.get("cost")
                if hp_cost is None and hp_info is not None:
                    hp_cost = hp_info.get("cost")
                cost_s = f"({hp_cost}G)" if hp_cost is not None else ""
                hp_parts.append(f"{hp_name}{cost_s}")
            cur_hp_tuple = tuple(cur_hp_keys)
            hp_changed = bool(prev_hp_keys is not None and cur_hp_tuple and cur_hp_tuple != prev_hp_keys)
            if cur_hp_tuple:
                prev_hp_keys = cur_hp_tuple
            hp_str = " / ".join(hp_parts)
            if hp_str and hp_changed:
                hp_str += f" {tr['ai_changed_tag']}"
            board = t_data["board_end"]
            hand = t_data["hand_end"]
            board_str = (
                " / ".join(fmt_minion(m, i) for i, m in enumerate(board, start=1))
                if board
                else tr["none"]
            )
            hand_str = ", ".join(fmt_hand_card(h) for h in hand) if hand else tr["none"]

            # ロビー全員の状況（戦闘前・1行に圧縮）
            lb_list = t_data.get("leaderboard", [])
            if lb_list:
                lb_parts = []
                for p in lb_list:
                    role = (
                        tr["ai_role_me"]
                        if p["is_me"]
                        else (tr["ai_role_opp"] if p["is_opponent"] else "")
                    )
                    t_s = f"★{p['tier_start']}→{p['tier_end']}" if p["tier_end"] != p["tier_start"] else f"★{p['tier_end']}"
                    tr_s = fmt_trinkets(p)
                    tr_part = f",{tr_s}" if tr_s else ""
                    lb_parts.append(
                        f"{format_place(p['place'], lang)}:{role}{resolve_hero(p)}({t_s},{fmt_life(p['hp'], p['armor'])},T{p['triples']}{tr_part})"
                    )
                lines.append(tr["ai_lobby_line"].format(items=" / ".join(lb_parts)))

            # 戦闘結果・相手盤面（ターン終了時の自分の盤面・手札を内包）
            if combat:
                res = combat["result"]
                dmg = combat["damage"]
                res_s = (
                    tr["ai_combat_win"].format(dmg=dmg)
                    if res == "WIN"
                    else (tr["ai_combat_loss"].format(dmg=dmg) if res == "LOSS" else tr["ai_combat_tie"])
                )
                my_before = combat.get("my_hp_before")
                my_after = combat.get("my_hp_after")
                if my_before and my_after:
                    b_s = fmt_life(my_before[0], my_before[1])
                    a_s = fmt_life(my_after[0], my_after[1])
                    life_diff = f"{b_s}→{a_s}" if b_s != a_s else a_s
                elif my_after:
                    life_diff = fmt_life(my_after[0], my_after[1])
                else:
                    life_diff = "?"

                opp_h = combat.get("opp_hero")
                opp_info = ""
                if opp_h:
                    opp_parts = [resolve_hero(opp_h)]
                    if opp_h.get("place"):
                        opp_parts.append(format_place(opp_h["place"], lang))
                    if "tier_start" in opp_h and "tier_end" in opp_h:
                        opp_parts.append(f"★{opp_h['tier_start']}→★{opp_h['tier_end']}")
                    if "hp" in opp_h:
                        opp_parts.append(f"HP{fmt_life(opp_h['hp'], opp_h.get('armor', 0))}")
                    if "triples" in opp_h:
                        opp_parts.append(tr["ai_opp_triples"].format(n=opp_h["triples"]))
                    tr_s = fmt_trinkets(opp_h)
                    if tr_s:
                        opp_parts.append(tr_s)
                    opp_hp_parts = []
                    for ohp in combat.get("opp_hero_powers", []):
                        ohp_cid = ohp["card_id"]
                        ohp_name = resolve_name(ohp_cid) if ohp_cid else (ohp.get("name") or tr["unknown"])
                        if ohp_cid and ohp_name == ohp_cid and ohp.get("name"):
                            ohp_name = ohp["name"]
                        ohp_info = lookup_card_entry(ohp_cid, by_card_id)
                        ohp_cost = ohp.get("cost")
                        if ohp_cost is None and ohp_info is not None:
                            ohp_cost = ohp_info.get("cost")
                        ocost_s = f"({ohp_cost}G)" if ohp_cost is not None else ""
                        opp_hp_parts.append(f"{ohp_name}{ocost_s}")
                    if opp_hp_parts:
                        opp_parts.append(f"{tr['ai_opp_hp_prefix']}{' / '.join(opp_hp_parts)}")
                    elif combat.get("opp_is_ghost"):
                        opp_parts.append(tr["ghost"])
                    opp_info = tr["ai_opp_info"].format(parts=" / ".join(opp_parts))

                lines.append(
                    tr["ai_combat_line"].format(res=res_s, life=life_diff, opp_info=opp_info)
                )
                opp_board = combat.get("opp_board", [])
                opp_board_str = (
                    " / ".join(fmt_minion(om, i) for i, om in enumerate(opp_board, start=1))
                    if opp_board
                    else tr["none"]
                )
                lines.append(
                    tr["ai_opp_board_line"].format(n=len(opp_board), board=opp_board_str)
                )
                if hp_str:
                    lines.append(tr["ai_my_hp_line"].format(hp=hp_str))
                lines.append(
                    tr["ai_my_board_line"].format(
                        tier=t_data["tier_end"],
                        gold=end_gold_s,
                        n=len(board),
                        board=board_str,
                    )
                )
                if hand:
                    lines.append(tr["ai_hand_line"].format(n=len(hand), hand=hand_str))
            else:
                lines.append(
                    tr["ai_end_turn_board_line"].format(
                        tier=t_data["tier_end"],
                        gold=end_gold_s,
                        n=len(board),
                        board=board_str,
                    )
                )
                if hp_str:
                    lines.append(tr["ai_my_hp_line"].format(hp=hp_str))
                if hand:
                    lines.append(tr["ai_hand_line"].format(n=len(hand), hand=hand_str))

            lines.append("")

    # 登場カード辞書（カテゴリ別に整形）
    catalog_entries = build_catalog_entries(used_card_ids, card_catalog)
    heroes_cat = []
    hero_powers_cat = []
    minions_cat = []
    spells_cat = []
    trinkets_cat = []
    others_cat = []

    for cid, item in catalog_entries.items():
        ctype = item.get("type", "")
        if ctype == "HERO":
            heroes_cat.append((cid, item))
        elif ctype == "HERO_POWER":
            hero_powers_cat.append((cid, item))
        elif ctype == "MINION":
            minions_cat.append((cid, item))
        elif ctype == "BATTLEGROUND_SPELL":
            spells_cat.append((cid, item))
        elif ctype == "BATTLEGROUND_TRINKET":
            trinkets_cat.append((cid, item))
        else:
            others_cat.append((cid, item))

    lines.append(tr["ai_catalog_title"])
    lines.append("")

    if heroes_cat:
        lines.append(tr["ai_cat_heroes"])
        for cid, item in sorted(heroes_cat, key=lambda x: x[1]["name"]):
            hp = item.get("hero_power")
            if hp:
                hp_cost = f"({hp['cost']}G) " if hp.get("cost") is not None else ""
                hp_text = hp.get("text", "")
                lines.append(
                    tr["ai_cat_hero_with_hp"]
                    .format(
                        name=item["name"],
                        cid=cid,
                        hp_name=hp["name"],
                        hp_cost=hp_cost,
                        hp_text=hp_text,
                    )
                    .rstrip()
                )
            else:
                lines.append(f"- {item['name']} ({cid})")
        lines.append("")

    if minions_cat:
        lines.append(tr["ai_cat_minions"])
        for cid, item in sorted(minions_cat, key=lambda x: (x[1].get("tier") or 99, x[1]["name"], cid)):
            tier_s = f"★{item['tier']} " if item.get("tier") is not None else ""
            gold_s = tr["ai_gold_tag"] if cid.endswith("_G") or item.get("golden") else ""
            tribes_s = f"[{'/'.join(item['tribes'])}] " if item.get("tribes") else ""
            stat_s = f"{item['atk']}/{item['hp']} " if "atk" in item and "hp" in item else ""
            text_s = f": {item['text']}" if item.get("text") else ""
            lines.append(f"- {tier_s}{gold_s}{item['name']} {tribes_s}{stat_s}({cid}){text_s}")
        lines.append("")

    if spells_cat:
        lines.append(tr["ai_cat_spells"])
        for cid, item in sorted(spells_cat, key=lambda x: (x[1].get("tier") or 99, x[1]["name"], cid)):
            tier_s = f"★{item['tier']} " if item.get("tier") is not None else ""
            cost_s = f"{item['cost']}G, " if item.get("cost") is not None else ""
            text_s = f": {item['text']}" if item.get("text") else ""
            lines.append(f"- {tier_s}{item['name']} ({cost_s}{cid}){text_s}")
        lines.append("")

    if trinkets_cat:
        lines.append(tr["ai_cat_trinkets"])
        for cid, item in sorted(trinkets_cat, key=lambda x: (x[1]["name"], cid)):
            cost_s = f"{item['cost']}G, " if item.get("cost") is not None else ""
            text_s = f": {item['text']}" if item.get("text") else ""
            lines.append(f"- {item['name']} ({cost_s}{cid}){text_s}")
        lines.append("")

    if hero_powers_cat:
        lines.append(tr["ai_cat_hero_powers"])
        for cid, item in sorted(hero_powers_cat, key=lambda x: (x[1]["name"], cid)):
            cost_s = f"{item['cost']}G, " if item.get("cost") is not None else ""
            text_s = f": {item['text']}" if item.get("text") else ""
            lines.append(f"- {item['name']} ({cost_s}{cid}){text_s}")
        lines.append("")

    if others_cat:
        lines.append(tr["ai_cat_others"])
        for cid, item in sorted(others_cat, key=lambda x: (x[1]["name"], cid)):
            cost_s = f"{item['cost']}G, " if item.get("cost") is not None else ""
            text_s = f": {item['text']}" if item.get("text") else ""
            lines.append(f"- {item['name']} ({cost_s}{cid}){text_s}")
        lines.append("")

    if used_dg_ids:
        lines.append(tr["ai_cat_dark_gifts"])
        seen_dg = set()
        for dg_cid in sorted(used_dg_ids):
            name, desc = dark_gift_db.get(dg_cid, (dg_cid, ""))
            if (name, desc) in seen_dg:
                continue
            seen_dg.add((name, desc))
            lines.append(f"- ✦ {name}: {desc}" if desc else f"- ✦ {name}")
        lines.append("")

    ensure_parent_dir(output_path)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def build_default_output_path(base_output=None, timestamp=None):
    """単発解析時のデフォルト出力ベースパス（日時付き: bg_review_rolls_YYYYMMDD_HHMMSS.html）を生成する"""
    ts = timestamp or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    default_name = f"bg_review_rolls_{ts}.html"
    if not base_output:
        return default_name
    if base_output.endswith(("/", "\\")) or os.path.isdir(base_output):
        return os.path.join(base_output, default_name)
    return base_output


def ensure_unique_output_base(
    base_output,
    split=False,
    game_numbers=None,
    emit_html=True,
    emit_ai=False,
    ai_only=False,
):
    """出力予定ファイルが既存ファイルと重複しないベースパスを返す（重複時は _2, _3 ... を付与）"""
    root, ext = os.path.splitext(base_output)
    if not ext:
        ext = ".html"

    def _candidate_paths(candidate_base):
        paths = []
        if split:
            for g_idx in (game_numbers or []):
                if emit_html:
                    paths.append(build_split_output_path(candidate_base, g_idx))
                if emit_ai:
                    paths.append(build_ai_output_path(candidate_base, game_idx=g_idx, ai_only=ai_only))
        else:
            if emit_html:
                paths.append(candidate_base)
            if emit_ai:
                paths.append(build_ai_output_path(candidate_base, game_idx=None, ai_only=ai_only))
        return paths

    candidate = base_output
    suffix = 2
    while any(os.path.exists(p) for p in _candidate_paths(candidate)):
        candidate = f"{root}_{suffix}{ext}"
        suffix += 1
    return candidate


def build_split_output_path(base_output, game_idx):
    """分割出力時のファイルパス（例: bg_review_rolls_game1.html）を生成する"""
    root, ext = os.path.splitext(base_output)
    if not ext:
        ext = ".html"
    return f"{root}_game{game_idx}{ext}"


def build_ai_output_path(base_output, game_idx=None, ai_only=False):
    """AI専用テキストの出力パス（例: bg_review_rolls_ai.md / bg_review_rolls_game1_ai.md）を生成する"""
    root, ext = os.path.splitext(base_output)
    if ai_only and ext.lower() in (".md", ".txt"):
        if game_idx is not None:
            return f"{root}_game{game_idx}{ext}"
        return base_output
    if game_idx is not None:
        return f"{root}_game{game_idx}_ai.md"
    return f"{root}_ai.md"


DEFAULT_WATCH_OUTPUT = os.path.join("reports", "bg_review.html")


def normalize_watch_base_output(base_output):
    """監視モード時の出力ベースパスを正規化する（未指定時は reports/bg_review.html）"""
    if not base_output:
        return DEFAULT_WATCH_OUTPUT
    if base_output.endswith(("/", "\\")) or os.path.isdir(base_output):
        return os.path.join(base_output, "bg_review.html")
    return base_output


def build_watch_output_path(base_output, game_idx, timestamp=None):
    """監視モード時の日時付きHTML出力パスを生成する（例: reports/bg_review_YYYYMMDD_HHMMSS_game1.html）"""
    ts = timestamp or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    effective = normalize_watch_base_output(base_output)
    root, ext = os.path.splitext(effective)
    if not ext:
        ext = ".html"
    return f"{root}_{ts}_game{game_idx}{ext}"


def build_watch_ai_output_path(base_output, game_idx, timestamp=None, ai_only=False):
    """監視モード時の日時付きAIテキスト出力パスを生成する"""
    ts = timestamp or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    effective = normalize_watch_base_output(base_output)
    root, ext = os.path.splitext(effective)
    if ai_only and ext.lower() in (".md", ".txt"):
        return f"{root}_{ts}_game{game_idx}{ext}"
    return f"{root}_{ts}_game{game_idx}_ai.md"


def open_html_in_browser(file_path):
    """生成したHTMLファイルをデフォルトブラウザの新規タブで開く"""
    abs_path = os.path.abspath(file_path)
    uri = pathlib.Path(abs_path).as_uri()
    return webbrowser.open_new_tab(uri)


def resolve_watch_log_path(explicit_log_file=None, log_dir=None):
    """監視対象の Power.log パスを解決する（未作成時は None）"""
    if log_dir is not None:
        return find_latest_power_log(log_dir=log_dir)
    if explicit_log_file is not None:
        if os.path.isdir(explicit_log_file):
            return find_latest_power_log(log_dir=explicit_log_file)
        return explicit_log_file if os.path.isfile(explicit_log_file) else None
    log_file = find_latest_power_log()
    if log_file and os.path.isfile(log_file):
        return log_file
    if os.path.isfile("Power.log"):
        return os.path.abspath("Power.log")
    return None


class PowerLogWatcher:
    """Power.log をバイトオフセット単位で増分スキャンし、完了したBG試合を検知する"""

    _RE_PLAYER = re.compile(rb"Player EntityID=\d+ PlayerID=(\d+) GameAccountId=\[hi=\d+ lo=(\d+)\]")
    _RE_GAME_TYPE = re.compile(rb"GameType=(\S+)")
    _RE_PLAYER_NAME = re.compile(rb"PlayerID=(\d+), PlayerName=(.+)")
    _RE_TAG_CHANGE = re.compile(rb"TAG_CHANGE Entity=(.+?) tag=(\S+) value=(\S+)")
    _BG_MARKERS = (
        b"CardID=TB_BaconShopBob",
        b"CardID=TB_BaconShop_8P_PlayerE",
        b"tag=BACON_BARTENDER_CARD_ID ",
        b"tag=TECH_LEVEL_MANA_GEM ",
    )

    def __init__(self, log_path):
        self.log_path = log_path
        self.reset()

    def reset(self):
        self.offset = 0
        self.games = []
        self._bg_count = 0
        self._current_my_pid = None
        self._current_my_name = None
        self._is_recruit_phase = False

    def _is_bg_entry(self, entry):
        return entry["is_battlegrounds"] is True or (
            entry["is_battlegrounds"] is None and entry["has_bg_marker"]
        )

    def _ensure_bg_index(self, entry):
        if entry["bg_index"] is None and entry["has_turn"] and self._is_bg_entry(entry):
            self._bg_count += 1
            entry["bg_index"] = self._bg_count

    def scan(self, now=None):
        """追記された完全な行だけを増分スキャンする。読み込みが進んだ場合 True を返す"""
        if now is None:
            now = time.monotonic()
        if not os.path.isfile(self.log_path):
            return False

        file_size = os.path.getsize(self.log_path)
        if file_size < self.offset:
            self.reset()
        if file_size == self.offset:
            return False

        progressed = False
        with open(self.log_path, "rb") as f:
            f.seek(self.offset)
            pos = self.offset
            for raw in f:
                if not raw.endswith(b"\n"):
                    break
                line_start = pos
                pos += len(raw)
                self.offset = pos
                progressed = True

                cur = self.games[-1] if self.games else None
                if cur is not None:
                    cur["last_activity_at"] = now

                if b"GameState.DebugPrint" not in raw:
                    continue

                if b"GameState.DebugPrintGame() - " in raw:
                    if cur is None:
                        continue
                    g_part = raw.split(b"GameState.DebugPrintGame() - ", 1)[1].strip()
                    m_gt = self._RE_GAME_TYPE.match(g_part)
                    if m_gt:
                        gtype = m_gt.group(1)
                        cur["is_battlegrounds"] = gtype.startswith(b"GT_BATTLEGROUNDS")
                        self._ensure_bg_index(cur)
                        continue
                    if cur["is_battlegrounds"] is False:
                        continue
                    m_pn = self._RE_PLAYER_NAME.match(g_part)
                    if m_pn and self._current_my_pid is not None and m_pn.group(1) == self._current_my_pid:
                        self._current_my_name = m_pn.group(2).strip()
                    continue

                if b"GameState.DebugPrintPower() - " not in raw:
                    continue
                p_part = raw.split(b"GameState.DebugPrintPower() - ", 1)[1].strip()

                if p_part.startswith(b"CREATE_GAME"):
                    if cur is not None and cur["end_offset"] is None:
                        cur["end_offset"] = line_start
                    new_entry = {
                        "raw_index": len(self.games),
                        "bg_index": None,
                        "start_offset": line_start,
                        "end_offset": None,
                        "is_battlegrounds": None,
                        "has_bg_marker": False,
                        "has_turn": False,
                        "state_complete": False,
                        "playstate_done": False,
                        "completed_at": None,
                        "last_activity_at": now,
                        "emitted": False,
                    }
                    self.games.append(new_entry)
                    self._current_my_pid = None
                    self._current_my_name = None
                    self._is_recruit_phase = False
                    continue

                if cur is None or cur["is_battlegrounds"] is False:
                    continue

                if not cur["has_bg_marker"]:
                    for marker in self._BG_MARKERS:
                        if marker in p_part:
                            cur["has_bg_marker"] = True
                            self._ensure_bg_index(cur)
                            break

                if b"Player EntityID=" in p_part:
                    m_pl = self._RE_PLAYER.search(p_part)
                    if m_pl and m_pl.group(2) != b"0":
                        self._current_my_pid = m_pl.group(1)
                    continue

                if b"TAG_CHANGE " not in p_part:
                    continue

                m_tc = self._RE_TAG_CHANGE.search(p_part)
                if not m_tc:
                    continue
                ent_name, tag, value = m_tc.groups()

                if ent_name == b"GameEntity" and tag == b"STATE" and value == b"COMPLETE":
                    cur["state_complete"] = True
                    if cur["completed_at"] is None:
                        cur["completed_at"] = now
                    continue

                if self._current_my_name and ent_name == self._current_my_name:
                    if tag == b"CURRENT_PLAYER":
                        self._is_recruit_phase = value == b"1"
                    elif tag == b"TURN" and self._is_recruit_phase:
                        try:
                            if int(value) > 0:
                                cur["has_turn"] = True
                                self._ensure_bg_index(cur)
                        except ValueError:
                            pass
                    elif tag == b"PLAYSTATE" and value in (b"WON", b"LOST"):
                        cur["playstate_done"] = True
                        if cur["completed_at"] is None:
                            cur["completed_at"] = now

        return progressed

    def mark_existing_completed_as_emitted(self):
        """すでに完了している試合を出力済みとしてマークし、スキップしたBG試合数を返す"""
        skipped = 0
        for entry in self.games:
            self._ensure_bg_index(entry)
            is_done = entry["state_complete"] or entry["end_offset"] is not None or entry["playstate_done"]
            if is_done and not entry["emitted"]:
                entry["emitted"] = True
                if entry["has_turn"] and self._is_bg_entry(entry):
                    skipped += 1
        return skipped

    def has_in_progress_bg_game(self):
        """未完了のまま進行中のBG試合があるか返す"""
        for entry in self.games:
            if entry["emitted"]:
                continue
            if entry["end_offset"] is None and not entry["state_complete"] and not entry["playstate_done"]:
                if entry["is_battlegrounds"] is not False:
                    return True
        return False

    def get_ready_games(self, now=None, fallback_grace_seconds=8.0):
        """出力可能な完了済みBG試合リストを返す"""
        if now is None:
            now = time.monotonic()
        ready = []
        for entry in self.games:
            if entry["emitted"]:
                continue
            self._ensure_bg_index(entry)
            if not (entry["has_turn"] and self._is_bg_entry(entry)):
                continue
            if entry["state_complete"] or entry["end_offset"] is not None:
                ready.append(entry)
            elif entry["playstate_done"] and (now - entry["last_activity_at"]) >= fallback_grace_seconds:
                ready.append(entry)
        return ready


def _log_watch(msg):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def emit_watched_game(
    log_path,
    game_entry,
    base_output,
    card_catalog,
    lang="ja",
    emit_html=True,
    emit_ai=False,
    ai_only=False,
    timestamp=None,
    use_local_images=True,
    image_cache_dir=None,
    refresh_cache=False,
    offline=False,
    refreshed_image_keys=None,
):
    """完了を検知した1試合分のみを解析してHTML/AIテキストを出力する"""
    parsed_games = parse_power_log(
        log_path,
        start_offset=game_entry["start_offset"],
        end_offset=game_entry["end_offset"],
    )
    if not parsed_games:
        return None

    game = parsed_games[0]
    game_idx = game_entry["bg_index"] or 1
    ts = timestamp or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    place = game.get("final_place")
    place_str = f"{format_place(place, lang)}・" if place is not None else ""
    turns_n = len(game["turns"])
    html_path = None

    if emit_html:
        html_path = build_watch_output_path(base_output, game_idx, timestamp=ts)
        generate_html(
            [game],
            html_path,
            card_catalog=card_catalog,
            game_numbers=[game_idx],
            lang=lang,
            use_local_images=use_local_images,
            image_cache_dir=image_cache_dir,
            refresh_cache=refresh_cache,
            offline=offline,
            refreshed_image_keys=refreshed_image_keys,
        )
        size_kb = os.path.getsize(html_path) / 1024
        _log_watch(
            f"HTML出力完了: {os.path.abspath(html_path)} （第 {game_idx} 試合 / {place_str}{turns_n}T / {size_kb:.1f} KB）"
        )

    if emit_ai:
        ai_path = build_watch_ai_output_path(base_output, game_idx, timestamp=ts, ai_only=ai_only)
        generate_ai_text(
            [game],
            ai_path,
            card_catalog=card_catalog,
            game_numbers=[game_idx],
            lang=lang,
        )
        size_kb = os.path.getsize(ai_path) / 1024
        _log_watch(
            f"AIテキスト出力完了: {os.path.abspath(ai_path)} （第 {game_idx} 試合 / {place_str}{turns_n}T / {size_kb:.1f} KB）"
        )

    return html_path


def watch_power_log(
    explicit_log_file=None,
    log_dir=None,
    base_output=None,
    lang="ja",
    emit_html=True,
    emit_ai=False,
    ai_only=False,
    auto_open=True,
    open_delay=0.0,
    interval=3.0,
    include_existing=False,
    card_catalog=None,
    refresh_cache=False,
    offline=False,
    online_images=False,
    image_cache_dir=None,
    fallback_grace_seconds=8.0,
    max_cycles=None,
    sleep_fn=time.sleep,
    open_fn=open_html_in_browser,
    now_fn=time.monotonic,
):
    """Power.log を定期監視し、バトルグラウンドの試合完了ごとにレポートを生成して開く"""
    effective_base = normalize_watch_base_output(base_output)
    if log_dir is None and explicit_log_file is not None and os.path.isdir(explicit_log_file):
        log_dir = explicit_log_file
        explicit_log_file = None

    if log_dir is not None:
        target_desc = f"{os.path.abspath(os.path.expanduser(log_dir))} 配下の最新 Power.log（新ログ自動追従）"
    elif explicit_log_file:
        target_desc = os.path.abspath(explicit_log_file)
    else:
        target_desc = "最新の Power.log（自動検出・新ログ自動追従）"
    if auto_open and emit_html:
        open_desc = f"有効（{open_delay:g}秒後）" if open_delay > 0 else "有効（即時）"
    else:
        open_desc = "無効"
    _log_watch("監視モードを開始します（Ctrl+C で終了）")
    _log_watch(f"  監視対象: {target_desc}")
    _log_watch(f"  出力ベース: {os.path.abspath(effective_base)}")
    _log_watch(f"  監視間隔: {interval:g}秒 / 自動オープン: {open_desc}")

    if card_catalog is None:
        card_catalog = fetch_card_catalog(
            lang=lang,
            refresh_cache=refresh_cache,
            offline=offline,
        )

    watcher = None
    pending_opens = []
    refreshed_image_keys = set()

    def _flush_pending_opens(cur_now):
        remaining = []
        for ready_at, path in pending_opens:
            if cur_now >= ready_at:
                try:
                    open_fn(path)
                    _log_watch(f"ブラウザで開きました: {os.path.abspath(path)}")
                except Exception as exc:
                    _log_watch(f"警告: ブラウザで開けませんでした（{exc}）: {os.path.abspath(path)}")
            else:
                remaining.append((ready_at, path))
        pending_opens[:] = remaining

    def _process_ready_games(cur_watcher, cur_now):
        ready_games = cur_watcher.get_ready_games(
            now=cur_now,
            fallback_grace_seconds=fallback_grace_seconds,
        )
        for entry in ready_games:
            entry["emitted"] = True
            try:
                html_path = emit_watched_game(
                    cur_watcher.log_path,
                    entry,
                    base_output=effective_base,
                    card_catalog=card_catalog,
                    lang=lang,
                    emit_html=emit_html,
                    emit_ai=emit_ai,
                    ai_only=ai_only,
                    use_local_images=not online_images,
                    image_cache_dir=image_cache_dir,
                    refresh_cache=refresh_cache,
                    offline=offline,
                    refreshed_image_keys=refreshed_image_keys,
                )
            except OSError as exc:
                entry["emitted"] = False
                _log_watch(f"警告: ログ解析に失敗しました（次回リトライします）: {exc}")
                continue

            if html_path and auto_open and emit_html:
                if open_delay > 0:
                    pending_opens.append((cur_now + open_delay, html_path))
                    _log_watch(f"{open_delay:g}秒後にブラウザで開きます: {os.path.basename(html_path)}")
                else:
                    try:
                        open_fn(html_path)
                        _log_watch(f"ブラウザで開きました: {os.path.abspath(html_path)}")
                    except Exception as exc:
                        _log_watch(f"警告: ブラウザで開けませんでした（{exc}）: {os.path.abspath(html_path)}")

    now = now_fn()
    initial_log = resolve_watch_log_path(explicit_log_file, log_dir=log_dir)
    if initial_log:
        watcher = PowerLogWatcher(initial_log)
        try:
            watcher.scan(now=now)
        except OSError as exc:
            _log_watch(f"警告: 初回スキャンに失敗しました（再試行します）: {exc}")
        _log_watch(f"監視中: {os.path.abspath(initial_log)}")
        if not include_existing:
            skipped = watcher.mark_existing_completed_as_emitted()
            if skipped > 0:
                _log_watch(f"既存の完了済み試合 {skipped} 件をスキップしました。次の試合終了を待機しています...")
            elif watcher.has_in_progress_bg_game():
                _log_watch("進行中の試合を検出しました。試合終了後に自動でレポートを生成します...")
            else:
                _log_watch("新しい試合の終了を待機しています...")
        else:
            _process_ready_games(watcher, now)
    else:
        _log_watch("Power.log がまだ見つかりません。Hearthstone の起動・ログ作成を待機しています...")

    cycles = 0
    try:
        while max_cycles is None or cycles < max_cycles:
            cycles += 1
            now = now_fn()
            _flush_pending_opens(now)

            latest_log = resolve_watch_log_path(explicit_log_file, log_dir=log_dir)
            if latest_log and (
                watcher is None or os.path.abspath(latest_log) != os.path.abspath(watcher.log_path)
            ):
                if watcher is not None:
                    try:
                        watcher.scan(now=now)
                        _process_ready_games(watcher, now)
                    except OSError:
                        pass
                watcher = PowerLogWatcher(latest_log)
                _log_watch(f"新しい Power.log を検出しました: {os.path.abspath(latest_log)}")

            if watcher is not None:
                try:
                    watcher.scan(now=now)
                    _process_ready_games(watcher, now)
                except OSError as exc:
                    _log_watch(f"警告: Power.log の読み込みに失敗しました（次回リトライします）: {exc}")

            now = now_fn()
            _flush_pending_opens(now)

            if max_cycles is not None and cycles >= max_cycles:
                break

            wait_sec = interval
            if pending_opens:
                next_open_at = min(ready_at for ready_at, _ in pending_opens)
                wait_sec = max(0.05, min(interval, next_open_at - now))
            sleep_fn(wait_sec)
    except KeyboardInterrupt:
        _log_watch("監視モードを終了しました。")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if _stream is not None and hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(errors="replace")
            except Exception:
                pass
    raw_argv = list(sys.argv[1:]) if argv is None else list(argv)
    parser = argparse.ArgumentParser(
        description="Hearthstone Power.log からバトルグラウンド振り返りHTML・AI分析用テキストを生成します（引数なし起動時は --watch と同じ監視モードで動作します）。"
    )
    parser.add_argument(
        "--log",
        dest="log_file",
        default=None,
        metavar="PATH",
        help="解析対象の Power.log パス（省略時は自動検出）",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="出力ベースファイル名（通常時デフォルト: bg_review_rolls_YYYYMMDD_HHMMSS.html / --watch 時デフォルト: reports/bg_review.html）",
    )
    parser.add_argument(
        "-s",
        "--split",
        action="store_true",
        help="試合ごとに個別ファイルへ分割出力する（HTML・AIテキスト両方に適用）",
    )
    parser.add_argument(
        "-g",
        "--game",
        type=int,
        nargs="+",
        default=None,
        help="出力する試合番号を指定（1始まり、複数指定可。例: --game 1 3）",
    )
    parser.add_argument(
        "-a",
        "--ai-text",
        action="store_true",
        help="HTMLに加えて、AI読み込み専用の超軽量Markdown（*_ai.md）も出力する",
    )
    parser.add_argument(
        "--ai-only",
        action="store_true",
        help="HTMLは生成せず、AI読み込み専用の超軽量Markdown（*_ai.md）のみ出力する",
    )
    parser.add_argument(
        "-l",
        "--lang",
        choices=SUPPORTED_LANGS,
        default="ja",
        help="出力レポート（HTML・AI用Markdown）の言語を指定（デフォルト: ja）",
    )
    parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="ローカルキャッシュを無視して HearthstoneJSON から最新カードマスタ・カード画像を再取得する",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="ネットワークアクセスを行わず、ローカルキャッシュ（未取得時は CardID）のみ使用する",
    )
    parser.add_argument(
        "--online-images",
        action="store_true",
        help="ローカル画像キャッシュを使わず、従来のオンラインURL（HearthstoneJSON）のみをHTMLに出力する（Web公開向け）",
    )
    parser.add_argument(
        "-w",
        "--watch",
        nargs="?",
        const="",
        default=None,
        metavar="LOG_PATH",
        help="Power.log または Logs フォルダを定期監視し、試合終了ごとに日時付きファイルを生成して自動でブラウザで開く（パス省略時は自動検出）",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=3.0,
        help="--watch 時の監視間隔（秒、デフォルト: 3.0）",
    )
    parser.add_argument(
        "--open",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="生成した HTML をデフォルトブラウザで自動で開くか（デフォルト: --watch 時は開く / 単発解析時は開かない）",
    )
    parser.add_argument(
        "--open-delay",
        type=float,
        default=0.0,
        help="--watch 時に試合終了検知からブラウザで開くまでの待機秒数（デフォルト: 0）",
    )
    parser.add_argument(
        "--include-existing",
        action="store_true",
        help="--watch 開始時にすでに Power.log 内で完了している試合も初回に生成する",
    )
    args = parser.parse_args(raw_argv)

    # 引数なし起動（exe のダブルクリック含む）は --watch と同じ監視モードにする
    if not raw_argv and args.watch is None:
        args.watch = ""

    if args.interval <= 0:
        parser.error("--interval は 0 より大きい値を指定してください。")
    if args.open_delay < 0:
        parser.error("--open-delay は 0 以上の値を指定してください。")

    emit_ai = args.ai_text or args.ai_only
    emit_html = not args.ai_only

    if args.watch is not None:
        if args.watch and args.log_file is not None:
            parser.error("--log と --watch のパスは同時に指定できません。")
        if args.game:
            print("注意: --watch モードでは --game オプションは無視され、新しく完了した全試合が出力されます。")

        watch_target = args.watch or args.log_file
        watch_log_file = None
        watch_log_dir = None
        if watch_target:
            expanded = os.path.expanduser(watch_target)
            if os.path.isfile(expanded):
                watch_log_file = expanded
            elif os.path.isdir(expanded):
                watch_log_dir = expanded
            elif os.path.splitext(expanded)[1].lower() == ".log":
                watch_log_file = expanded
            else:
                watch_log_dir = expanded

        auto_open = emit_html and args.open is not False
        watch_power_log(
            explicit_log_file=watch_log_file,
            log_dir=watch_log_dir,
            base_output=args.output,
            lang=args.lang,
            emit_html=emit_html,
            emit_ai=emit_ai,
            ai_only=args.ai_only,
            auto_open=auto_open,
            open_delay=args.open_delay,
            interval=args.interval,
            include_existing=args.include_existing,
            refresh_cache=args.refresh_cache,
            offline=args.offline,
            online_images=args.online_images,
        )
        return

    is_auto_output = (
        not args.output
        or args.output.endswith(("/", "\\"))
        or os.path.isdir(args.output)
    )

    if args.log_file is not None:
        if not os.path.isfile(args.log_file):
            if os.path.isdir(args.log_file):
                print(
                    f"ディレクトリが指定されました: {args.log_file}\n"
                    f"監視モードでフォルダを指定する場合は `--watch {args.log_file}` を使用してください。"
                )
            else:
                print(f"指定されたログファイルが見つかりませんでした: {args.log_file}")
            sys.exit(1)
        log_file = args.log_file
    else:
        log_file = find_latest_power_log()
        if (not log_file or not os.path.exists(log_file)) and os.path.exists("Power.log"):
            log_file = "Power.log"
        if not log_file or not os.path.exists(log_file):
            print("Power.log が見つかりませんでした。--log でファイルパスを指定してください。")
            sys.exit(1)

    print(f"解析中: {log_file}")
    parsed_games = parse_power_log(log_file)
    if not parsed_games:
        print("バトルグラウンドの試合が見つかりませんでした。")
        sys.exit(1)

    target_pairs = list(enumerate(parsed_games, start=1))
    if args.game:
        wanted = set(args.game)
        target_pairs = [(idx, g) for idx, g in target_pairs if idx in wanted]
        if not target_pairs:
            print(f"指定された試合番号 {args.game} は存在しません（全 {len(parsed_games)} 試合）。")
            sys.exit(1)

    card_catalog = fetch_card_catalog(
        lang=args.lang,
        refresh_cache=args.refresh_cache,
        offline=args.offline,
    )

    output_base = build_default_output_path(args.output)
    if is_auto_output:
        output_base = ensure_unique_output_base(
            output_base,
            split=args.split,
            game_numbers=[idx for idx, _ in target_pairs],
            emit_html=emit_html,
            emit_ai=emit_ai,
            ai_only=args.ai_only,
        )

    generated_html_paths = []
    refreshed_image_keys = set()

    if args.split:
        for game_idx, game in target_pairs:
            place = game.get("final_place")
            place_str = f"{format_place(place, args.lang)}・" if place is not None else ""
            turns_n = len(game["turns"])
            if emit_html:
                out_path = build_split_output_path(output_base, game_idx)
                generate_html(
                    [game],
                    out_path,
                    card_catalog=card_catalog,
                    game_numbers=[game_idx],
                    lang=args.lang,
                    use_local_images=not args.online_images,
                    refresh_cache=args.refresh_cache,
                    offline=args.offline,
                    refreshed_image_keys=refreshed_image_keys,
                )
                generated_html_paths.append(out_path)
                size_kb = os.path.getsize(out_path) / 1024
                print(f"HTML出力完了: {os.path.abspath(out_path)} （第 {game_idx} 試合 / {place_str}{turns_n}T / {size_kb:.1f} KB）")
            if emit_ai:
                ai_path = build_ai_output_path(output_base, game_idx=game_idx, ai_only=args.ai_only)
                generate_ai_text(
                    [game],
                    ai_path,
                    card_catalog=card_catalog,
                    game_numbers=[game_idx],
                    lang=args.lang,
                )
                size_kb = os.path.getsize(ai_path) / 1024
                print(f"AIテキスト出力完了: {os.path.abspath(ai_path)} （第 {game_idx} 試合 / {place_str}{turns_n}T / {size_kb:.1f} KB）")
    else:
        game_nums = [idx for idx, _ in target_pairs]
        games_to_write = [g for _, g in target_pairs]
        if emit_html:
            generate_html(
                games_to_write,
                output_base,
                card_catalog=card_catalog,
                game_numbers=game_nums,
                lang=args.lang,
                use_local_images=not args.online_images,
                refresh_cache=args.refresh_cache,
                offline=args.offline,
                refreshed_image_keys=refreshed_image_keys,
            )
            generated_html_paths.append(output_base)
            size_kb = os.path.getsize(output_base) / 1024
            print(f"HTML出力完了: {os.path.abspath(output_base)} （{len(games_to_write)} / 全 {len(parsed_games)} 試合 / {size_kb:.1f} KB）")
        if emit_ai:
            ai_path = build_ai_output_path(output_base, game_idx=None, ai_only=args.ai_only)
            generate_ai_text(
                games_to_write,
                ai_path,
                card_catalog=card_catalog,
                game_numbers=game_nums,
                lang=args.lang,
            )
            size_kb = os.path.getsize(ai_path) / 1024
            print(f"AIテキスト出力完了: {os.path.abspath(ai_path)} （{len(games_to_write)} / 全 {len(parsed_games)} 試合 / {size_kb:.1f} KB）")

    if args.open:
        for html_path in generated_html_paths:
            open_html_in_browser(html_path)


if __name__ == "__main__":
    main()
