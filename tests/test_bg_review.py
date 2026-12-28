import gzip
import html
import io
import json
import os
import re
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

import bg_review


SAMPLE_RAW_CARDS_EN = [
    {
        "id": "TB_BaconShop_HERO_43",
        "dbfId": 60367,
        "name": "Dinotamer Brann",
        "type": "HERO",
        "heroPowerDbfId": 60368,
    },
    {
        "id": "TB_BaconShop_HERO_43_Buddy_HP",
        "dbfId": 60368,
        "name": "Battle Brand",
        "type": "HERO_POWER",
        "cost": 0,
        "text": "[x]<b>Passive</b>\nAfter you buy 5 <b>Battlecry</b> minions, get a Brann Bronzebeard.",
    },
    {
        "id": "TB_BaconShop_HERO_40",
        "dbfId": 60360,
        "name": "Sir Finley Mrrgglton",
        "type": "HERO",
    },
    {
        "id": "BG28_HERO_801",
        "dbfId": 100001,
        "name": "Doctor Holli'dae",
        "type": "HERO",
        "heroPowerDbfId": 100002,
    },
    {
        "id": "BG28_HERO_801p",
        "dbfId": 100002,
        "name": "Blessing of the Nine Frogs",
        "type": "HERO_POWER",
        "cost": 1,
        "text": "Get a random Tavern spell.",
    },
    {
        "id": "BG_Minion_01",
        "dbfId": 200001,
        "name": "Razorfen Geomancer",
        "type": "MINION",
        "techLevel": 1,
        "attack": 3,
        "health": 1,
        "races": ["QUILBOAR"],
        "text": "<b>Battlecry:</b> Get a <b>Blood Gem</b>.",
    },
    {
        "id": "BG_Minion_02",
        "dbfId": 200002,
        "name": "Rodeo Performer",
        "type": "MINION",
        "techLevel": 5,
        "attack": 3,
        "health": 4,
        "text": "<b>Battlecry:</b> <b>Discover</b> a Tavern spell.",
    },
    {
        "id": "BG_Minion_03",
        "dbfId": 200003,
        "name": "Scarlet Skull",
        "type": "MINION",
        "techLevel": 2,
        "attack": 2,
        "health": 1,
        "races": ["UNDEAD"],
        "text": "<b>Reborn</b>",
    },
    {
        "id": "BG_Spell_01",
        "dbfId": 200010,
        "name": "Tavern Coin",
        "type": "BATTLEGROUND_SPELL",
        "techLevel": 1,
        "cost": 1,
        "text": "Gain 1 Gold.",
    },
    {
        "id": "BG30_MagicItem_001",
        "dbfId": 300001,
        "name": "Dragon Skull",
        "type": "BATTLEGROUND_TRINKET",
        "cost": 2,
        "text": "At the start of each turn, get a Dragon.",
    },
    {
        "id": "BG36_MidGameEffect_000t1",
        "dbfId": 400001,
        "name": "Harpy's Talons",
        "type": "SPELL",
        "text": "<b>Divine Shield</b>, <b>Windfury</b>",
    },
]

SAMPLE_RAW_CARDS_JA = [
    {
        "id": "TB_BaconShop_HERO_43",
        "dbfId": 60367,
        "name": "恐竜使いブラン",
        "type": "HERO",
        "heroPowerDbfId": 60368,
    },
    {
        "id": "TB_BaconShop_HERO_43_Buddy_HP",
        "dbfId": 60368,
        "name": "バトルブランド",
        "type": "HERO_POWER",
        "cost": 0,
        "text": "[x]<b>常時発動</b>\n雄叫びミニオンを5体買った後、ブラン・ブロンズビアードを1体得る。",
    },
    {
        "id": "TB_BaconShop_HERO_40",
        "dbfId": 60360,
        "name": "サー・フィンレー・マルグルトン",
        "type": "HERO",
    },
    {
        "id": "BG28_HERO_801",
        "dbfId": 100001,
        "name": "ドクター・ホリ＝デイ",
        "type": "HERO",
        "heroPowerDbfId": 100002,
    },
    {
        "id": "BG28_HERO_801p",
        "dbfId": 100002,
        "name": "九蛙の祝福",
        "type": "HERO_POWER",
        "cost": 1,
        "text": "ランダムな酒場の呪文を1枚得る。",
    },
    {
        "id": "BG_Minion_01",
        "dbfId": 200001,
        "name": "レイザーフェン・ジオマンサー",
        "type": "MINION",
        "techLevel": 1,
        "attack": 3,
        "health": 1,
        "races": ["QUILBOAR"],
        "text": "<b>雄叫び:</b> <b>血の宝石</b>を1個得る。",
    },
    {
        "id": "BG_Minion_02",
        "dbfId": 200002,
        "name": "ロデオ・パフォーマー",
        "type": "MINION",
        "techLevel": 5,
        "attack": 3,
        "health": 4,
        "text": "<b>雄叫び:</b> 酒場の呪文を1枚<b>発見</b>する。",
    },
    {
        "id": "BG_Minion_03",
        "dbfId": 200003,
        "name": "スカーレット・スカル",
        "type": "MINION",
        "techLevel": 2,
        "attack": 2,
        "health": 1,
        "races": ["UNDEAD"],
        "text": "<b>蘇り</b>",
    },
    {
        "id": "BG_Spell_01",
        "dbfId": 200010,
        "name": "酒場のコイン",
        "type": "BATTLEGROUND_SPELL",
        "techLevel": 1,
        "cost": 1,
        "text": "1ゴールドを獲得する。",
    },
    {
        "id": "BG30_MagicItem_001",
        "dbfId": 300001,
        "name": "ドラゴンの頭蓋骨",
        "type": "BATTLEGROUND_TRINKET",
        "cost": 2,
        "text": "各ターンの開始時、ドラゴンを1体得る。",
    },
    {
        "id": "BG36_MidGameEffect_000t1",
        "dbfId": 400001,
        "name": "ハーピーの爪",
        "type": "SPELL",
        "text": "<b>聖なる盾</b>、<b>疾風</b>",
    },
]


def build_synthetic_power_log():
    """非BG試合 + BG試合（スペース入りプレイヤー名・リロール・凍結・発見・恵み・戦闘・途中終了）を含む合成ログ"""
    lines = [
        # --- 1. 非バトルグラウンド試合（除外されるべき） ---
        "D 10:00:00.000 GameState.DebugPrintPower() - CREATE_GAME",
        "D 10:00:00.001 GameState.DebugPrintGame() - GameType=GT_RANKED",
        "D 10:00:00.002 GameState.DebugPrintPower() - Player EntityID=2 PlayerID=1 GameAccountId=[hi=1 lo=123]",
        "D 10:00:00.003 GameState.DebugPrintGame() - PlayerID=1, PlayerName=Test Player#1234",
        "D 10:00:00.004 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=CURRENT_PLAYER value=1",
        "D 10:00:00.005 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=TURN value=1",
        # --- 2. バトルグラウンド試合 ---
        "D 10:05:00.000 GameState.DebugPrintPower() - CREATE_GAME",
        "D 10:05:00.001 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
        "D 10:05:00.002 GameState.DebugPrintPower() - Player EntityID=2 PlayerID=1 GameAccountId=[hi=144 lo=99999]",
        "D 10:05:00.003 GameState.DebugPrintPower() -     tag=NEXT_OPPONENT_PLAYER_ID value=2",
        "D 10:05:00.004 GameState.DebugPrintPower() - Player EntityID=3 PlayerID=15 GameAccountId=[hi=0 lo=0]",
        "D 10:05:00.005 GameState.DebugPrintGame() - PlayerID=1, PlayerName=Test Player#1234",
        # 開始時ヒーロー選択肢（1枠はリロール前→変更後、1枠はロック）
        "D 10:05:00.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_40",
        "D 10:05:00.011 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
        "D 10:05:00.012 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=11 CardID=BG28_HERO_801",
        "D 10:05:00.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
        "D 10:05:00.014 GameState.DebugPrintPower() -     tag=BACON_LOCKED_MULLIGAN_HERO value=1",
        "D 10:05:00.015 GameState.DebugPrintPower() - CHANGE_ENTITY - Updating Entity=[entityName=恐竜使いブラン id=10 zone=HAND] CardID=TB_BaconShop_HERO_43",
        "D 10:05:00.020 GameState.DebugPrintEntityChoices() - id=1 Player=Test Player#1234 TaskList=1 ChoiceType=MULLIGAN CountMin=1 CountMax=1",
        "D 10:05:00.021 GameState.DebugPrintEntityChoices() -   Entities[0]=[entityName=恐竜使いブラン id=10 cardId=TB_BaconShop_HERO_43]",
        "D 10:05:00.022 GameState.DebugPrintEntityChoices() -   Entities[1]=[entityName=ドクター・ホリ＝デイ id=11 cardId=BG28_HERO_801]",
        "D 10:05:00.025 GameState.DebugPrintEntitiesChosen() - id=1 Player=Test Player#1234 EntitiesCount=1",
        "D 10:05:00.026 GameState.DebugPrintEntitiesChosen() -   Entities[0]=[entityName=恐竜使いブラン id=10 cardId=TB_BaconShop_HERO_43]",
        # 自分のヒーロー & ヒロパ & アップグレードボタン
        "D 10:05:01.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=HERO_ENTITY value=10",
        "D 10:05:01.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=恐竜使いブラン id=10 zone=PLAY] tag=HEALTH value=30 DEF CHANGE",
        "D 10:05:01.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=恐竜使いブラン id=10 zone=PLAY] tag=ARMOR value=10",
        "D 10:05:01.003 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=恐竜使いブラン id=10 zone=PLAY] tag=PLAYER_LEADERBOARD_PLACE value=1",
        "D 10:05:01.004 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=恐竜使いブラン id=10 zone=PLAY] tag=BACON_FIRST_TRINKET_DATABASE_ID value=300001",
        "D 10:05:01.005 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=12 CardID=TB_BaconShop_HERO_43_Buddy_HP",
        "D 10:05:01.006 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
        "D 10:05:01.007 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:01.008 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO_POWER",
        "D 10:05:01.009 GameState.DebugPrintPower() -     tag=COST value=0",
        "D 10:05:01.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=13 CardID=TB_BaconShopTechUp02_Button",
        "D 10:05:01.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
        "D 10:05:01.012 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:01.013 GameState.DebugPrintPower() -     tag=COST value=5",
        # リーダーボード上の対戦相手（日本語ログ由来の entityName を持つ）
        "D 10:05:01.020 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=20 CardID=BG28_HERO_801",
        "D 10:05:01.021 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:01.022 GameState.DebugPrintPower() -     tag=ZONE value=SETASIDE",
        "D 10:05:01.023 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
        "D 10:05:01.024 GameState.DebugPrintPower() -     tag=PLAYER_ID value=2",
        "D 10:05:01.025 GameState.DebugPrintPower() -     tag=PLAYER_LEADERBOARD_PLACE value=2",
        "D 10:05:01.026 GameState.DebugPrintPower() -     tag=PLAYER_TECH_LEVEL value=1",
        "D 10:05:01.027 GameState.DebugPrintPower() -     tag=HEALTH value=30",
        "D 10:05:01.028 GameState.DebugPrintPower() -     tag=ARMOR value=12",
        "D 10:05:01.029 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=ドクター・ホリ＝デイ id=20 zone=SETASIDE] tag=PLAYER_TRIPLES value=1",
        # --- ターン1 雇用フェーズ ---
        "D 10:05:02.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=CURRENT_PLAYER value=1",
        "D 10:05:02.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=TURN value=1",
        "D 10:05:02.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=RESOURCES value=3",
        "D 10:05:02.003 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=RESOURCES_USED value=0",
        # 初期酒場（キルボア1体 + アンデッド1体）
        "D 10:05:02.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=101 CardID=BG_Minion_01",
        "D 10:05:02.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:02.012 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:02.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
        "D 10:05:02.014 GameState.DebugPrintPower() -     tag=ATK value=3",
        "D 10:05:02.015 GameState.DebugPrintPower() -     tag=HEALTH value=1",
        "D 10:05:02.016 GameState.DebugPrintPower() -     tag=IS_BACON_POOL_MINION value=1",
        "D 10:05:02.017 GameState.DebugPrintPower() -     tag=BACON_SUBSET_QUILLBOAR value=1",
        "D 10:05:02.020 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=102 CardID=BG_Minion_03",
        "D 10:05:02.021 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:02.022 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:02.023 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
        "D 10:05:02.024 GameState.DebugPrintPower() -     tag=ATK value=2",
        "D 10:05:02.025 GameState.DebugPrintPower() -     tag=HEALTH value=1",
        "D 10:05:02.026 GameState.DebugPrintPower() -     tag=IS_BACON_POOL_MINION value=1",
        "D 10:05:02.027 GameState.DebugPrintPower() -     tag=BACON_SUBSET_UNDEAD value=1",
        "D 10:05:02.030 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
        # 異常値タグ（クラッシュしないことを確認）
        "D 10:05:02.035 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=レイザーフェン・ジオマンサー id=101] tag=ATK value=NOT_A_NUMBER",
        # 購入して盤面に出す + 恵みエンチャントを付与
        "D 10:05:02.040 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=RESOURCES_USED value=3",
        "D 10:05:02.041 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=レイザーフェン・ジオマンサー id=101] tag=CONTROLLER value=1",
        "D 10:05:02.042 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=レイザーフェン・ジオマンサー id=101] tag=ZONE value=HAND",
        "D 10:05:02.043 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=レイザーフェン・ジオマンサー id=101] tag=ZONE value=PLAY",
        "D 10:05:02.044 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=レイザーフェン・ジオマンサー id=101] tag=ZONE_POSITION value=1",
        "D 10:05:02.045 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=レイザーフェン・ジオマンサー id=101] tag=DIVINE_SHIELD value=1",
        "D 10:05:02.046 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=150 CardID=EDR_100t1e",
        "D 10:05:02.047 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:02.048 GameState.DebugPrintPower() -     tag=ATTACHED value=101",
        # ゴールデンミニオン由来の発見（_G サフィックスの名前解決テスト）
        "D 10:05:02.050 GameState.DebugPrintEntityChoices() - id=2 Player=Test Player#1234 TaskList=2 ChoiceType=GENERAL CountMin=1 CountMax=1",
        "D 10:05:02.051 GameState.DebugPrintEntityChoices() -   Source=[entityName=ロデオ・パフォーマー id=200 cardId=BG_Minion_02_G]",
        "D 10:05:02.052 GameState.DebugPrintEntityChoices() -   Entities[0]=[entityName=酒場のコイン id=201 cardId=BG_Spell_01]",
        "D 10:05:02.053 GameState.DebugPrintEntitiesChosen() - id=2 Player=Test Player#1234 EntitiesCount=1",
        "D 10:05:02.054 GameState.DebugPrintEntitiesChosen() -   Entities[0]=[entityName=酒場のコイン id=201 cardId=BG_Spell_01]",
        # 残った酒場ミニオン(102)を凍結して次ターンへ持ち越す
        "D 10:05:02.060 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=スカーレット・スカル id=102] tag=FROZEN value=1",
        # --- ターン1 戦闘フェーズ ---
        "D 10:05:10.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=CURRENT_PLAYER value=0",
        "D 10:05:10.005 GameState.DebugPrintPower() - TAG_CHANGE Entity=[id=102] tag=ZONE value=SETASIDE",
        "D 10:05:10.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=300 CardID=BG28_HERO_801",
        "D 10:05:10.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:10.012 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:10.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
        "D 10:05:10.014 GameState.DebugPrintPower() -     tag=HEALTH value=30",
        "D 10:05:10.015 GameState.DebugPrintPower() -     tag=ARMOR value=12",
        "D 10:05:10.016 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=301 CardID=BG28_HERO_801p",
        "D 10:05:10.017 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:10.018 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:10.019 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO_POWER",
        "D 10:05:10.020 GameState.DebugPrintPower() -     tag=COST value=1",
        "D 10:05:10.021 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=302 CardID=BG_Minion_03",
        "D 10:05:10.022 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:10.023 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:10.024 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
        "D 10:05:10.025 GameState.DebugPrintPower() -     tag=ATK value=2",
        "D 10:05:10.026 GameState.DebugPrintPower() -     tag=HEALTH value=1",
        "D 10:05:10.027 GameState.DebugPrintPower() -     tag=REBORN value=1",
        "D 10:05:10.030 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
        "D 10:05:10.040 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=[entityName=恐竜使いブラン id=10 zone=PLAY]",
        "D 10:05:10.041 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=ドクター・ホリ＝デイ id=300] tag=PREDAMAGE value=4",
        "D 10:05:10.050 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_END",
        # --- ターン2 雇用フェーズ（凍結持ち越し + リロール + 戦闘中EOF） ---
        "D 10:05:20.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=CURRENT_PLAYER value=1",
        "D 10:05:20.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=TURN value=2",
        "D 10:05:20.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=RESOURCES value=4",
        "D 10:05:20.003 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=RESOURCES_USED value=0",
        "D 10:05:20.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=401 CardID=BG_Minion_03",
        "D 10:05:20.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:20.012 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:20.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
        "D 10:05:20.014 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=402 CardID=BG_Spell_01",
        "D 10:05:20.015 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:20.016 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:20.017 GameState.DebugPrintPower() -     tag=CARDTYPE value=BATTLEGROUND_SPELL",
        "D 10:05:20.020 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
        # リロール実行
        "D 10:05:20.030 GameState.DebugPrintPower() - BLOCK_START BlockType=PLAY Entity=[entityName=リロール id=50 cardId=TB_BaconShop_8p_Reroll_Button]",
        "D 10:05:20.031 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=RESOURCES_USED value=1",
        "D 10:05:20.032 GameState.DebugPrintPower() - TAG_CHANGE Entity=[id=401] tag=ZONE value=REMOVEDFROMGAME",
        "D 10:05:20.033 GameState.DebugPrintPower() - TAG_CHANGE Entity=[id=402] tag=ZONE value=REMOVEDFROMGAME",
        "D 10:05:20.034 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=403 CardID=BG_Minion_02",
        "D 10:05:20.035 GameState.DebugPrintPower() -     tag=CONTROLLER value=15",
        "D 10:05:20.036 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
        "D 10:05:20.037 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
        # 戦闘開始後に MAIN_END 無しで EOF（戦闘結果が確定されることを確認）
        "D 10:05:30.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=CURRENT_PLAYER value=0",
        "D 10:05:30.010 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=[entityName=ドクター・ホリ＝デイ id=300 zone=PLAY]",
        "D 10:05:30.011 GameState.DebugPrintPower() - TAG_CHANGE Entity=[entityName=恐竜使いブラン id=10] tag=PREDAMAGE value=5",
    ]
    return "\n".join(lines) + "\n"


class TestHelpers(unittest.TestCase):
    def test_normalize_lang_and_locale(self):
        self.assertEqual(bg_review.normalize_lang("EN"), "en")
        self.assertEqual(bg_review.normalize_lang("ja"), "ja")
        self.assertEqual(bg_review.normalize_lang("fr"), "ja")
        self.assertEqual(bg_review.get_hs_locale("en"), "enUS")
        self.assertEqual(bg_review.get_hs_locale("ja"), "jaJP")

    def test_format_place(self):
        self.assertEqual(bg_review.format_place(1, "ja"), "1位")
        self.assertEqual(bg_review.format_place(1, "en"), "1st")
        self.assertEqual(bg_review.format_place(2, "en"), "2nd")
        self.assertEqual(bg_review.format_place(3, "en"), "3rd")
        self.assertEqual(bg_review.format_place(4, "en"), "4th")
        self.assertEqual(bg_review.format_place(11, "en"), "11th")
        self.assertEqual(bg_review.format_place(12, "en"), "12th")
        self.assertEqual(bg_review.format_place(13, "en"), "13th")
        self.assertEqual(bg_review.format_place(21, "en"), "21st")

    def test_normalize_dark_gift_id(self):
        self.assertEqual(bg_review.normalize_dark_gift_id("EDR_100t1e"), "BG36_MidGameEffect_000t1")
        self.assertEqual(bg_review.normalize_dark_gift_id("BG36_MidGameEffect_000t4e2"), "BG36_MidGameEffect_000t4")
        self.assertEqual(bg_review.normalize_dark_gift_id("BG_Minion_01"), "")

    def test_clean_card_text(self):
        self.assertEqual(
            bg_review.clean_card_text("[x]<b>雄叫び:</b>\nテスト（0回）", lang="ja"),
            "雄叫び:テスト",
        )
        self.assertEqual(
            bg_review.clean_card_text("[x]<b>Battlecry:</b>\nTest\xa0(0)", lang="en"),
            "Battlecry: Test",
        )

    def test_safe_int(self):
        self.assertEqual(bg_review.safe_int("42"), 42)
        self.assertEqual(bg_review.safe_int("BAD", default=7), 7)
        self.assertIsNone(bg_review.safe_int_or_none("BAD"))
        self.assertEqual(bg_review.safe_int_or_none("0"), 0)

    def test_lookup_hero_name_prefers_catalog_over_log_name(self):
        en_cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")
        used = set()
        name = bg_review.lookup_hero_name(
            {"card_id": "BG28_HERO_801", "name": "ドクター・ホリ＝デイ"},
            en_cat["by_card_id"],
            "Unknown",
            used_card_ids=used,
        )
        self.assertEqual(name, "Doctor Holli'dae")
        self.assertIn("BG28_HERO_801", used)

        # 未登録カードはログ由来の name にフォールバックする
        fallback = bg_review.lookup_hero_name(
            {"card_id": "BG99_NEW_HERO", "name": "新ヒーロー"},
            en_cat["by_card_id"],
            "Unknown",
        )
        self.assertEqual(fallback, "新ヒーロー")

    def test_lookup_discover_source_handles_golden_suffix(self):
        en_cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")
        used = set()
        label = bg_review.lookup_discover_source(
            {"source_cid": "BG_Minion_02_G", "source_name": "ロデオ・パフォーマー"},
            bg_review.DISCOVER_SOURCE_LABELS_BY_LANG["en"],
            en_cat["by_card_id"],
            "Discover",
            used_card_ids=used,
        )
        self.assertEqual(label, "Rodeo Performer")
        self.assertIn("BG_Minion_02_G", used)

    def test_output_path_builders(self):
        self.assertEqual(
            bg_review.build_default_output_path(timestamp="20261228_140500"),
            "bg_review_rolls_20261228_140500.html",
        )
        self.assertEqual(
            bg_review.build_default_output_path("out/custom.html", timestamp="20261228_140500"),
            "out/custom.html",
        )
        self.assertEqual(
            bg_review.build_default_output_path("out_dir/", timestamp="20261228_140500"),
            os.path.join("out_dir/", "bg_review_rolls_20261228_140500.html"),
        )
        self.assertEqual(bg_review.build_split_output_path("out.html", 2), "out_game2.html")
        self.assertEqual(bg_review.build_split_output_path("out", 1), "out_game1.html")
        self.assertEqual(bg_review.build_ai_output_path("out.html"), "out_ai.md")
        self.assertEqual(bg_review.build_ai_output_path("out.html", game_idx=3), "out_game3_ai.md")
        self.assertEqual(bg_review.build_ai_output_path("review.md", ai_only=True), "review.md")
        self.assertEqual(bg_review.build_ai_output_path("review.md", game_idx=2, ai_only=True), "review_game2.md")


class TestParserAndGenerators(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(self.log_path, "w", encoding="utf-8") as f:
            f.write(build_synthetic_power_log())
        self.catalog_en = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")
        self.catalog_ja = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_JA, lang="ja")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_parse_power_log_full_flow(self):
        games = bg_review.parse_power_log(self.log_path)
        self.assertEqual(len(games), 1)
        game = games[0]

        self.assertEqual(game["hero_card_id"], "TB_BaconShop_HERO_43")
        self.assertEqual(game["final_place"], 1)
        self.assertEqual(len(game["hero_choices"]), 2)
        self.assertEqual(game["hero_choices"][0]["history"], ["TB_BaconShop_HERO_40", "TB_BaconShop_HERO_43"])
        self.assertTrue(game["hero_choices"][0]["chosen"])
        self.assertTrue(game["hero_choices"][1]["locked"])

        # 種族推定
        self.assertIn("QUILLBOAR", game["active_tribes"])
        self.assertIn("UNDEAD", game["active_tribes"])

        # ターン1検証
        t1 = game["turns"][1]
        self.assertEqual(t1["upgrade_cost_start"], 5)
        self.assertEqual(t1["gold_start"], 3)
        self.assertEqual(t1["gold_end"], 0)
        self.assertEqual(len(t1["rolls"]), 1)
        self.assertEqual(t1["rolls"][0]["offered"], ["BG_Minion_01", "BG_Minion_03"])
        self.assertEqual(t1["rolls"][0]["bought"], ["BG_Minion_01"])
        self.assertEqual(len(t1["discovers"]), 1)
        self.assertEqual(t1["discovers"][0]["source_cid"], "BG_Minion_02_G")

        # 盤面ミニオン + ATTACHED 経由の悪夢の恵み + 異常ATK無視
        self.assertEqual(len(t1["board_end"]), 1)
        self.assertEqual(t1["board_end"][0]["atk"], 3)
        self.assertTrue(t1["board_end"][0]["divine_shield"])
        self.assertEqual(t1["board_end"][0]["dark_gifts"], ["BG36_MidGameEffect_000t1"])

        # 戦闘結果（WIN +4）
        self.assertIsNotNone(t1["combat"])
        self.assertEqual(t1["combat"]["result"], "WIN")
        self.assertEqual(t1["combat"]["damage"], 4)
        self.assertEqual(len(t1["combat"]["opp_board"]), 1)

        # ターン2検証（凍結持ち越し・リロール・EOF時戦闘確定）
        t2 = game["turns"][2]
        self.assertEqual(len(t2["rolls"]), 2)
        self.assertEqual(t2["rolls"][0]["carried_over"], ["BG_Minion_03"])
        self.assertEqual(t2["rolls"][0]["offered"], ["BG_Spell_01"])
        self.assertEqual(t2["rolls"][1]["offered"], ["BG_Minion_02"])
        self.assertIsNotNone(t2["combat"])
        self.assertEqual(t2["combat"]["result"], "LOSS")
        self.assertEqual(t2["combat"]["damage"], 5)

    def test_english_outputs_have_no_japanese_hero_or_golden_discover_leaks(self):
        games = bg_review.parse_power_log(self.log_path)
        html_out = os.path.join(self.tmp_dir.name, "nested", "en_report.html")
        ai_out = os.path.join(self.tmp_dir.name, "nested", "en_report_ai.md")

        bg_review.generate_html(games, html_out, card_catalog=self.catalog_en, lang="en", offline=True)
        bg_review.generate_ai_text(games, ai_out, card_catalog=self.catalog_en, lang="en")

        with open(html_out, encoding="utf-8") as f:
            html_text = f.read()
        with open(ai_out, encoding="utf-8") as f:
            ai_text = f.read()

        for text in (html.unescape(html_text), ai_text):
            self.assertIn("Dinotamer Brann", text)
            self.assertIn("Doctor Holli'dae", text)
            self.assertIn("Rodeo Performer", text)
            self.assertIn("Harpy's Talons", text)
            self.assertNotIn("恐竜使いブラン", text)
            self.assertNotIn("ドクター・ホリ＝デイ", text)
            self.assertNotIn("ロデオ・パフォーマー", text)

    def test_japanese_outputs_render_correctly(self):
        games = bg_review.parse_power_log(self.log_path)
        html_out = os.path.join(self.tmp_dir.name, "ja_report.html")
        ai_out = os.path.join(self.tmp_dir.name, "ja_report_ai.md")

        bg_review.generate_html(games, html_out, card_catalog=self.catalog_ja, lang="ja", offline=True)
        bg_review.generate_ai_text(games, ai_out, card_catalog=self.catalog_ja, lang="ja")

        with open(html_out, encoding="utf-8") as f:
            html_text = f.read()
        with open(ai_out, encoding="utf-8") as f:
            ai_text = f.read()

        for text in (html_text, ai_text):
            self.assertIn("恐竜使いブラン", text)
            self.assertIn("ドクター・ホリ＝デイ", text)
            self.assertIn("ロデオ・パフォーマー", text)
            self.assertIn("ハーピーの爪", text)


class _FakeHTTPResponse:
    def __init__(self, body_bytes, headers=None):
        self._body = body_bytes
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestCatalogCache(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_cache_populated_and_reused_without_network(self):
        gz_payload = gzip.compress(json.dumps(SAMPLE_RAW_CARDS_EN).encode("utf-8"))
        fake_resp = _FakeHTTPResponse(
            gz_payload,
            headers={"Content-Encoding": "gzip", "ETag": '"v1"'},
        )
        with mock.patch("urllib.request.urlopen", return_value=fake_resp) as m_open:
            cat1 = bg_review.fetch_card_catalog(lang="en", cache_dir=self.tmp_dir.name)
            self.assertEqual(m_open.call_count, 1)
            self.assertEqual(cat1["by_card_id"]["BG28_HERO_801"]["name"], "Doctor Holli'dae")
            self.assertEqual(cat1["by_dbf_id"][300001]["name"], "Dragon Skull")

            # 2回目はキャッシュヒットしネットワークアクセスなし
            cat2 = bg_review.fetch_card_catalog(lang="en", cache_dir=self.tmp_dir.name)
            self.assertEqual(m_open.call_count, 1)
            self.assertEqual(cat2["by_card_id"]["BG28_HERO_801"]["name"], "Doctor Holli'dae")
            self.assertEqual(cat2["dark_gifts"]["BG36_MidGameEffect_000t1"][0], "Harpy's Talons")

    def test_offline_and_stale_cache_fallback(self):
        cache_path = os.path.join(self.tmp_dir.name, "cards_catalog_enUS.json.gz")
        cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")
        bg_review._save_catalog_cache(cache_path, cat, etag='"old-etag"')

        # オフラインモードでは TTL=0 でもキャッシュを使用しネットワークアクセスしない
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("must not call network")):
            loaded = bg_review.fetch_card_catalog(
                lang="en", offline=True, cache_dir=self.tmp_dir.name, cache_ttl=0
            )
            self.assertEqual(loaded["by_card_id"]["TB_BaconShop_HERO_43"]["name"], "Dinotamer Brann")

        # ネットワーク障害時も期限切れキャッシュにフォールバックする
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            loaded = bg_review.fetch_card_catalog(
                lang="en", cache_dir=self.tmp_dir.name, cache_ttl=0
            )
            self.assertEqual(loaded["by_card_id"]["TB_BaconShop_HERO_43"]["name"], "Dinotamer Brann")

    def test_etag_304_not_modified(self):
        cache_path = os.path.join(self.tmp_dir.name, "cards_catalog_enUS.json.gz")
        cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")
        bg_review._save_catalog_cache(cache_path, cat, etag='"v-etag"')

        err_304 = urllib.error.HTTPError(
            url="https://api.hearthstonejson.com/v1/latest/enUS/cards.json",
            code=304,
            msg="Not Modified",
            hdrs={},
            fp=io.BytesIO(b""),
        )
        with mock.patch("urllib.request.urlopen", side_effect=err_304) as m_open:
            loaded = bg_review.fetch_card_catalog(
                lang="en", cache_dir=self.tmp_dir.name, cache_ttl=0
            )
            self.assertEqual(m_open.call_count, 1)
            req = m_open.call_args[0][0]
            self.assertEqual(req.get_header("If-none-match"), '"v-etag"')
            self.assertEqual(loaded["by_card_id"]["TB_BaconShop_HERO_43"]["name"], "Dinotamer Brann")

    def test_refresh_cache_bypasses_fresh_cache(self):
        cache_path = os.path.join(self.tmp_dir.name, "cards_catalog_enUS.json.gz")
        old_cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN[:1], lang="en")
        bg_review._save_catalog_cache(cache_path, old_cat, etag='"old"')

        gz_payload = gzip.compress(json.dumps(SAMPLE_RAW_CARDS_EN).encode("utf-8"))
        fake_resp = _FakeHTTPResponse(
            gz_payload,
            headers={"Content-Encoding": "gzip", "ETag": '"new"'},
        )
        with mock.patch("urllib.request.urlopen", return_value=fake_resp) as m_open:
            refreshed = bg_review.fetch_card_catalog(
                lang="en", refresh_cache=True, cache_dir=self.tmp_dir.name
            )
            self.assertEqual(m_open.call_count, 1)
            self.assertIn("BG28_HERO_801", refreshed["by_card_id"])
            req = m_open.call_args[0][0]
            self.assertIsNone(req.get_header("If-none-match"))

    def test_cache_preserves_related_card_and_rejects_old_version(self):
        cache_path = os.path.join(self.tmp_dir.name, "cards_catalog_jaJP.json.gz")
        raw_cards = [
            {
                "id": "BG37_041",
                "dbfId": 900001,
                "name": "見回りガーゴイル",
                "type": "MINION",
                "techLevel": 4,
                "attack": 4,
                "health": 4,
                "races": ["UNDEAD"],
                "text": "<b>断末魔:</b> 「不浄なる儀式」を1枚得る。",
                "battlegroundsRelatedCard": 900002,
            },
            {
                "id": "BG37_900",
                "dbfId": 900002,
                "name": "不浄なる儀式",
                "type": "BATTLEGROUND_SPELL",
                "techLevel": 5,
                "cost": 2,
                "text": "この対戦中、自分のアンデッドは+2/+2を得る。",
            },
        ]
        cat = bg_review._build_catalog_from_cards(raw_cards, lang="ja")
        self.assertEqual(cat["by_card_id"]["BG37_041"]["related_card_dbf_id"], 900002)

        bg_review._save_catalog_cache(cache_path, cat, etag='"v2"')
        loaded, meta = bg_review._load_catalog_cache(cache_path)
        self.assertIsNotNone(loaded)
        self.assertEqual(meta["etag"], '"v2"')
        self.assertEqual(loaded["by_card_id"]["BG37_041"]["related_card_dbf_id"], 900002)
        self.assertEqual(loaded["by_dbf_id"][900002]["id"], "BG37_900")

        # 旧キャッシュバージョン (version=1) は無効として破棄される
        old_payload = {
            "version": 1,
            "fetched_at": 1700000000.0,
            "etag": '"v1"',
            "catalog": {
                "dark_gifts": {},
                "by_dbf_id": {},
                "by_card_id": {},
            },
        }
        with gzip.open(cache_path, "wt", encoding="utf-8") as f:
            json.dump(old_payload, f)
        stale_cat, stale_meta = bg_review._load_catalog_cache(cache_path)
        self.assertIsNone(stale_cat)
        self.assertIsNone(stale_meta)


class TestRelatedCardCatalog(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.raw_cards = [
            {
                "id": "BG37_041",
                "dbfId": 900001,
                "name": "見回りガーゴイル",
                "type": "MINION",
                "techLevel": 4,
                "attack": 4,
                "health": 4,
                "races": ["UNDEAD"],
                "text": "<b>断末魔:</b> 「不浄なる儀式」を1枚得る。",
                "battlegroundsRelatedCard": 900002,
            },
            {
                "id": "BG37_041_G",
                "dbfId": 900011,
                "name": "見回りガーゴイル",
                "type": "MINION",
                "techLevel": 4,
                "attack": 8,
                "health": 8,
                "races": ["UNDEAD"],
                "text": "<b>断末魔:</b> 「不浄なる儀式」を2枚得る。",
            },
            {
                "id": "BG37_900",
                "dbfId": 900002,
                "name": "不浄なる儀式",
                "type": "BATTLEGROUND_SPELL",
                "techLevel": 5,
                "cost": 2,
                "text": "この対戦中、自分のアンデッドは+2/+2を得る。",
            },
            {
                "id": "BG37_514",
                "dbfId": 900003,
                "name": "不吉なウーズ",
                "type": "MINION",
                "techLevel": 3,
                "attack": 2,
                "health": 3,
                "text": "<b>断末魔:</b> 膨張ウーズを1体得る。",
                "battlegroundsRelatedCard": 900004,
            },
            {
                "id": "BG36_305",
                "dbfId": 900004,
                "name": "膨張ウーズ",
                "type": "MINION",
                "techLevel": 1,
                "attack": 1,
                "health": 1,
                "text": "<b>雄叫び:</b> 味方のミニオン1体に+1/+1を付与する。",
            },
            {
                "id": "BG37_863",
                "dbfId": 900005,
                "name": "グレイミストの潜入者",
                "type": "MINION",
                "techLevel": 5,
                "attack": 5,
                "health": 5,
                "text": "「ブランの出たとこ勝負」を1枚得る。",
                "battlegroundsRelatedCard": 900006,
            },
            {
                "id": "BGS_Treasures_030",
                "dbfId": 900006,
                "name": "ブランの出たとこ勝負",
                "type": "SPELL",
                "cost": 0,
                "text": "次のターンの終了時まで、自分の雄叫びは2回発動する。",
            },
            {
                "id": "BG_CFM_315",
                "dbfId": 900007,
                "name": "野良猫",
                "type": "MINION",
                "techLevel": 1,
                "attack": 1,
                "health": 1,
                "races": ["BEAST"],
                "text": "<b>雄叫び:</b> 1/1の虎猫を1体召喚する。",
                "battlegroundsRelatedCard": 900008,
            },
            {
                "id": "BG_CFM_315t",
                "dbfId": 900008,
                "name": "虎猫",
                "type": "MINION",
                "techLevel": 1,
                "attack": 1,
                "health": 1,
                "races": ["BEAST"],
                "text": "",
            },
            {
                "id": "BG36_Minion_Btn",
                "dbfId": 900009,
                "name": "ボタン参照ミニオン",
                "type": "MINION",
                "techLevel": 2,
                "attack": 2,
                "health": 2,
                "text": "何らかの効果。",
                "battlegroundsRelatedCard": 900010,
            },
            {
                "id": "BG36_Button_DarkGift",
                "dbfId": 900010,
                "name": "悪夢の恵み",
                "type": "GAME_MODE_BUTTON",
                "text": "#EXPANDLIST",
            },
            # 連鎖参照: ChainA -> ChainB -> ChainC
            {
                "id": "BG_Chain_A",
                "dbfId": 900020,
                "name": "連鎖A",
                "type": "MINION",
                "techLevel": 3,
                "attack": 3,
                "health": 3,
                "text": "連鎖Bを得る。",
                "battlegroundsRelatedCard": 900021,
            },
            {
                "id": "BG_Chain_B",
                "dbfId": 900021,
                "name": "連鎖B",
                "type": "MINION",
                "techLevel": 2,
                "attack": 2,
                "health": 2,
                "text": "連鎖Cを召喚する。",
                "battlegroundsRelatedCard": 900022,
            },
            {
                "id": "BG_Chain_C",
                "dbfId": 900022,
                "name": "連鎖C",
                "type": "MINION",
                "techLevel": 1,
                "attack": 2,
                "health": 3,
                "text": "<b>挑発</b>",
            },
            # 循環参照: CycleX <-> CycleY
            {
                "id": "BG_Cycle_X",
                "dbfId": 900030,
                "name": "循環X",
                "type": "SPELL",
                "text": "循環Yに変わる。",
                "battlegroundsRelatedCard": 900031,
            },
            {
                "id": "BG_Cycle_Y",
                "dbfId": 900031,
                "name": "循環Y",
                "type": "SPELL",
                "text": "循環Xに変わる。",
                "battlegroundsRelatedCard": 900030,
            },
            # ヒーロー -> 初期ヒロパ -> 変身後ヒロパ
            {
                "id": "BG_Hero_Transform",
                "dbfId": 900040,
                "name": "変身ヒーロー",
                "type": "HERO",
                "heroPowerDbfId": 900041,
            },
            {
                "id": "BG_HP_Before",
                "dbfId": 900041,
                "name": "変身前ヒロパ",
                "type": "HERO_POWER",
                "cost": 0,
                "text": "条件を満たすと変身後ヒロパになる。",
                "battlegroundsRelatedCard": 900042,
            },
            {
                "id": "BG_HP_After",
                "dbfId": 900042,
                "name": "変身後ヒロパ",
                "type": "HERO_POWER",
                "cost": 1,
                "text": "ナーガを1体発見する。",
            },
        ]
        self.catalog = bg_review._build_catalog_from_cards(self.raw_cards, lang="ja")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_expand_derived_tavern_spell_and_golden_fallback(self):
        entries = bg_review.build_catalog_entries({"BG37_041"}, self.catalog)
        self.assertIn("BG37_041", entries)
        self.assertIn("BG37_900", entries)
        self.assertEqual(entries["BG37_900"]["name"], "不浄なる儀式")
        self.assertEqual(entries["BG37_900"]["type"], "BATTLEGROUND_SPELL")

        # ゴールデン版に battlegroundsRelatedCard が無くても基底カードから補完される
        gold_entries = bg_review.build_catalog_entries({"BG37_041_G"}, self.catalog)
        self.assertIn("BG37_041_G", gold_entries)
        self.assertIn("BG37_900", gold_entries)

    def test_filter_includes_text_tokens_and_spells_excludes_vanilla_and_buttons(self):
        entries = bg_review.build_catalog_entries(
            {"BG37_514", "BG37_863", "BG_CFM_315", "BG36_Minion_Btn"},
            self.catalog,
        )
        # 効果テキスト付きトークンミニオン・通常SPELLは含まれる
        self.assertIn("BG36_305", entries)
        self.assertIn("BGS_Treasures_030", entries)
        # 効果テキストのないバニラトークン・GAME_MODE_BUTTONは除外される
        self.assertNotIn("BG_CFM_315t", entries)
        self.assertNotIn("BG36_Button_DarkGift", entries)

    def test_expand_chained_and_cyclic_references(self):
        chain_entries = bg_review.build_catalog_entries({"BG_Chain_A"}, self.catalog)
        self.assertIn("BG_Chain_A", chain_entries)
        self.assertIn("BG_Chain_B", chain_entries)
        self.assertIn("BG_Chain_C", chain_entries)

        # 循環参照でも無限ループせず終了する
        cycle_entries = bg_review.build_catalog_entries({"BG_Cycle_X"}, self.catalog)
        self.assertEqual(set(cycle_entries.keys()), {"BG_Cycle_X", "BG_Cycle_Y"})

    def test_expand_hero_power_related_card(self):
        entries = bg_review.build_catalog_entries({"BG_Hero_Transform"}, self.catalog)
        self.assertIn("BG_Hero_Transform", entries)
        self.assertIn("BG_HP_After", entries)
        self.assertEqual(entries["BG_HP_After"]["type"], "HERO_POWER")

    def test_generate_ai_text_and_html_include_derived_spell(self):
        game = {
            "hero_card_id": "BG_Hero_Transform",
            "hero_choices": [],
            "active_tribes": ["UNDEAD"],
            "banned_tribes": [],
            "final_place": 1,
            "turns": {
                1: {
                    "rolls": [
                        {
                            "roll_index": 0,
                            "offered": ["BG37_041"],
                            "carried_over": [],
                            "bought": [],
                            "gold_start": 10,
                            "max_gold_start": 10,
                            "gold_end": 10,
                            "max_gold_end": 10,
                        }
                    ],
                    "dark_gifts": [],
                    "discovers": [],
                    "tier_start": 4,
                    "tier_end": 4,
                    "upgrade_cost_start": 9,
                    "gold_start": 10,
                    "max_gold_start": 10,
                    "gold_end": 10,
                    "max_gold_end": 10,
                    "hero_powers_end": [],
                    "board_end": [],
                    "hand_end": [],
                    "opp_pid": None,
                    "lb_tiers_start": {},
                    "leaderboard": [],
                    "my_hp_start": (30, 0),
                    "my_hp_end_recruit": (30, 0),
                    "combat": None,
                    "end_recorded": True,
                }
            },
        }
        ai_path = os.path.join(self.tmp_dir.name, "derived_ai.md")
        html_path = os.path.join(self.tmp_dir.name, "derived.html")

        bg_review.generate_ai_text([game], ai_path, card_catalog=self.catalog, lang="ja")
        with open(ai_path, "r", encoding="utf-8") as f:
            ai_text = f.read()
        self.assertIn("### 酒場の呪文", ai_text)
        self.assertIn("不浄なる儀式", ai_text)
        self.assertIn("BG37_900", ai_text)
        self.assertIn("この対戦中、自分のアンデッドは+2/+2を得る。", ai_text)
        self.assertIn("変身後ヒロパ", ai_text)

        bg_review.generate_html([game], html_path, card_catalog=self.catalog, lang="ja", offline=True)
        with open(html_path, "r", encoding="utf-8") as f:
            html_text = f.read()
        self.assertIn('"BG37_900"', html_text)
        self.assertIn("不浄なる儀式", html_text)


class TestCLIAndLogDiscovery(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_find_latest_power_log_uses_env_var(self):
        d1 = os.path.join(self.tmp_dir.name, "Hearthstone_2026_01_01")
        d2 = os.path.join(self.tmp_dir.name, "Hearthstone_2026_01_02")
        os.makedirs(d1)
        os.makedirs(d2)
        p1 = os.path.join(d1, "Power.log")
        p2 = os.path.join(d2, "Power.log")
        with open(p1, "w", encoding="utf-8") as f:
            f.write("old")
        with open(p2, "w", encoding="utf-8") as f:
            f.write("new")
        os.utime(p1, (1000, 1000))
        os.utime(p2, (2000, 2000))

        with mock.patch.dict(os.environ, {"HEARTHSTONE_LOG_DIR": self.tmp_dir.name}):
            self.assertEqual(bg_review.find_latest_power_log(), p2)

    def test_explicit_missing_log_file_does_not_fallback_to_cwd(self):
        orig_cwd = os.getcwd()
        try:
            os.chdir(self.tmp_dir.name)
            with open("Power.log", "w", encoding="utf-8") as f:
                f.write(build_synthetic_power_log())
            with self.assertRaises(SystemExit) as cm:
                bg_review.main(["--log", "nonexistent.log", "--offline"])
            self.assertEqual(cm.exception.code, 1)
        finally:
            os.chdir(orig_cwd)

    def test_cli_end_to_end_offline(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(build_synthetic_power_log())

        cache_dir = os.path.join(self.tmp_dir.name, "cache")
        en_cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")
        bg_review._save_catalog_cache(
            os.path.join(cache_dir, "cards_catalog_enUS.json.gz"),
            en_cat,
        )

        out_html = os.path.join(self.tmp_dir.name, "out", "report.html")
        with mock.patch.dict(os.environ, {"BG_REVIEW_CACHE_DIR": cache_dir}):
            bg_review.main(["--log", log_path, "--ai-text", "--lang", "en", "--offline", "-o", out_html])

        out_ai = os.path.join(self.tmp_dir.name, "out", "report_ai.md")
        self.assertTrue(os.path.isfile(out_html))
        self.assertTrue(os.path.isfile(out_ai))
        with open(out_ai, encoding="utf-8") as f:
            ai_text = f.read()
        self.assertIn("Doctor Holli'dae", ai_text)
        self.assertNotIn("ドクター・ホリ＝デイ", ai_text)

    def test_cli_default_output_has_timestamp_and_avoids_overwrite(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(build_synthetic_power_log())

        work_dir = os.path.join(self.tmp_dir.name, "work")
        os.makedirs(work_dir)
        ja_cat = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_JA, lang="ja")

        fixed_now = bg_review.datetime.datetime(2026, 12, 28, 14, 5, 0)

        class _FixedDateTime(bg_review.datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed_now

        orig_cwd = os.getcwd()
        os.chdir(work_dir)
        try:
            with mock.patch.object(bg_review, "fetch_card_catalog", return_value=ja_cat), \
                 mock.patch.object(bg_review.datetime, "datetime", _FixedDateTime):
                # 1回目: 日時付きファイル名で HTML と AI Markdown を出力
                bg_review.main(["--log", log_path, "-a", "--offline"])
                first_html = os.path.join(work_dir, "bg_review_rolls_20261228_140500.html")
                first_ai = os.path.join(work_dir, "bg_review_rolls_20261228_140500_ai.md")
                self.assertTrue(os.path.isfile(first_html))
                self.assertTrue(os.path.isfile(first_ai))

                # 2回目（同秒実行）: 既存ファイルを上書きせず _2 サフィックスで別名出力
                bg_review.main(["--log", log_path, "-a", "--offline"])
                second_html = os.path.join(work_dir, "bg_review_rolls_20261228_140500_2.html")
                second_ai = os.path.join(work_dir, "bg_review_rolls_20261228_140500_2_ai.md")
                self.assertTrue(os.path.isfile(second_html))
                self.assertTrue(os.path.isfile(second_ai))

                # ディレクトリを -o 指定した場合もそのフォルダ内に日時付きで出力
                sub_dir = os.path.join(work_dir, "out_dir")
                os.makedirs(sub_dir)
                bg_review.main(["--log", log_path, "-a", "--offline", "-o", sub_dir])
                self.assertTrue(os.path.isfile(os.path.join(sub_dir, "bg_review_rolls_20261228_140500.html")))
                self.assertTrue(os.path.isfile(os.path.join(sub_dir, "bg_review_rolls_20261228_140500_ai.md")))

                # --split 指定時にも重複回避が働く
                bg_review.main(["--log", log_path, "-a", "-s", "--offline"])
                bg_review.main(["--log", log_path, "-a", "-s", "--offline"])
                self.assertTrue(os.path.isfile(os.path.join(work_dir, "bg_review_rolls_20261228_140500_game1.html")))
                self.assertTrue(os.path.isfile(os.path.join(work_dir, "bg_review_rolls_20261228_140500_game1_ai.md")))
                self.assertTrue(os.path.isfile(os.path.join(work_dir, "bg_review_rolls_20261228_140500_2_game1.html")))
                self.assertTrue(os.path.isfile(os.path.join(work_dir, "bg_review_rolls_20261228_140500_2_game1_ai.md")))
        finally:
            os.chdir(orig_cwd)




def _make_completed_bg_game_log(playstate="WON", include_state_complete=True):
    """完了済みの1試合分合成ログを返す"""
    base = build_synthetic_power_log()
    extra = [
        f"D 10:05:35.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=PLAYSTATE value={playstate}",
    ]
    if include_state_complete:
        extra.append(
            "D 10:05:35.300 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE"
        )
    return base + "\n".join(extra) + "\n"


class TestWatchMode(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.ja_catalog = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_JA, lang="ja")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_watch_output_path_builders(self):
        self.assertEqual(
            bg_review.build_watch_output_path(None, 1, timestamp="20261130_190000"),
            os.path.join("reports", "bg_review_20261130_190000_game1.html"),
        )
        sub_dir = os.path.join(self.tmp_dir.name, "my_reports")
        os.makedirs(sub_dir)
        self.assertEqual(
            bg_review.build_watch_output_path(sub_dir, 2, timestamp="20261130_190000"),
            os.path.join(sub_dir, "bg_review_20261130_190000_game2.html"),
        )
        self.assertEqual(
            bg_review.build_watch_output_path("out/custom.html", 3, timestamp="20261130_190000"),
            "out/custom_20261130_190000_game3.html",
        )
        self.assertEqual(
            bg_review.build_watch_ai_output_path("out/custom.html", 3, timestamp="20261130_190000"),
            "out/custom_20261130_190000_game3_ai.md",
        )
        self.assertEqual(
            bg_review.build_watch_ai_output_path("out/notes.md", 3, timestamp="20261130_190000", ai_only=True),
            "out/notes_20261130_190000_game3.md",
        )

    def test_parse_power_log_byte_range_matches_full_parse(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        game1 = _make_completed_bg_game_log(playstate="WON")
        game2 = _make_completed_bg_game_log(playstate="LOST")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(game1)
            f.write(game2)

        watcher = bg_review.PowerLogWatcher(log_path)
        self.assertTrue(watcher.scan(now=10.0))
        ready = watcher.get_ready_games(now=10.0)
        self.assertEqual([g["bg_index"] for g in ready], [1, 2])

        full_games = bg_review.parse_power_log(log_path)
        self.assertEqual(len(full_games), 2)
        for idx, entry in enumerate(ready):
            chunk_games = bg_review.parse_power_log(
                log_path,
                start_offset=entry["start_offset"],
                end_offset=entry["end_offset"],
            )
            self.assertEqual(len(chunk_games), 1)
            self.assertEqual(chunk_games[0], full_games[idx])

    def test_watch_skips_existing_and_emits_new_game_with_ai_text(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(_make_completed_bg_game_log(playstate="WON"))

        out_dir = os.path.join(self.tmp_dir.name, "reports")
        opened = []
        clock = {"now": 100.0}

        def fake_sleep(sec):
            clock["now"] += sec
            # 1回目の待機中に2試合目が完了したシミュレーション
            if len(opened) == 0:
                with open(log_path, "a", encoding="utf-8", newline="\n") as f:
                    f.write(_make_completed_bg_game_log(playstate="LOST"))

        bg_review.watch_power_log(
            explicit_log_file=log_path,
            base_output=out_dir + os.sep,
            lang="ja",
            emit_html=True,
            emit_ai=True,
            auto_open=True,
            open_delay=0.0,
            interval=1.0,
            include_existing=False,
            card_catalog=self.ja_catalog,
            offline=True,
            max_cycles=2,
            sleep_fn=fake_sleep,
            open_fn=opened.append,
            now_fn=lambda: clock["now"],
        )

        # 既存の第1試合はスキップされ、新規の第2試合だけ生成＆オープンされる
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].endswith("_game2.html"))
        self.assertTrue(os.path.isfile(opened[0]))
        ai_path = opened[0].replace(".html", "_ai.md")
        self.assertTrue(os.path.isfile(ai_path))

    def test_watch_in_progress_game_at_startup_emits_when_finished(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        # 起動時はまだ試合途中（STATE=COMPLETE なし）
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_synthetic_power_log())

        out_dir = os.path.join(self.tmp_dir.name, "reports")
        opened = []
        clock = {"now": 50.0}
        appended = {"done": False}

        def fake_sleep(sec):
            clock["now"] += sec
            if not appended["done"]:
                appended["done"] = True
                with open(log_path, "a", encoding="utf-8", newline="\n") as f:
                    f.write(
                        "D 10:05:35.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=PLAYSTATE value=WON\n"
                        "D 10:05:35.300 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE\n"
                    )

        bg_review.watch_power_log(
            explicit_log_file=log_path,
            base_output=out_dir + os.sep,
            lang="ja",
            emit_html=True,
            auto_open=True,
            interval=1.0,
            include_existing=False,
            card_catalog=self.ja_catalog,
            offline=True,
            max_cycles=2,
            sleep_fn=fake_sleep,
            open_fn=opened.append,
            now_fn=lambda: clock["now"],
        )

        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].endswith("_game1.html"))
        self.assertTrue(os.path.isfile(opened[0]))

    def test_watch_switches_to_newer_power_log_automatically(self):
        d1 = os.path.join(self.tmp_dir.name, "Hearthstone_2026_01_01_00_00_00")
        d2 = os.path.join(self.tmp_dir.name, "Hearthstone_2026_01_02_00_00_00")
        os.makedirs(d1)
        p1 = os.path.join(d1, "Power.log")
        with open(p1, "w", encoding="utf-8", newline="\n") as f:
            f.write(_make_completed_bg_game_log(playstate="WON"))
        os.utime(p1, (1000, 1000))

        out_dir = os.path.join(self.tmp_dir.name, "reports")
        opened = []
        clock = {"now": 10.0}
        created_new = {"done": False}

        def fake_sleep(sec):
            clock["now"] += sec
            if not created_new["done"]:
                created_new["done"] = True
                os.makedirs(d2)
                p2 = os.path.join(d2, "Power.log")
                with open(p2, "w", encoding="utf-8", newline="\n") as f:
                    f.write(_make_completed_bg_game_log(playstate="WON"))
                os.utime(p2, (2000, 2000))

        with mock.patch.dict(os.environ, {"HEARTHSTONE_LOG_DIR": self.tmp_dir.name}):
            bg_review.watch_power_log(
                explicit_log_file=None,
                base_output=out_dir + os.sep,
                lang="ja",
                emit_html=True,
                auto_open=True,
                interval=1.0,
                include_existing=False,
                card_catalog=self.ja_catalog,
                offline=True,
                max_cycles=2,
                sleep_fn=fake_sleep,
                open_fn=opened.append,
                now_fn=lambda: clock["now"],
            )

        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].endswith("_game1.html"))

    def test_watch_open_delay_and_no_open(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(_make_completed_bg_game_log(playstate="WON"))

        out_dir = os.path.join(self.tmp_dir.name, "reports_delay")
        open_events = []
        clock = {"now": 100.0}

        def fake_sleep(sec):
            clock["now"] += sec

        bg_review.watch_power_log(
            explicit_log_file=log_path,
            base_output=out_dir + os.sep,
            lang="ja",
            emit_html=True,
            auto_open=True,
            open_delay=10.0,
            interval=5.0,
            include_existing=True,
            card_catalog=self.ja_catalog,
            offline=True,
            max_cycles=4,
            sleep_fn=fake_sleep,
            open_fn=lambda path: open_events.append((clock["now"], path)),
            now_fn=lambda: clock["now"],
        )

        self.assertEqual(len(open_events), 1)
        self.assertGreaterEqual(open_events[0][0], 110.0)

        # auto_open=False の場合は生成するがブラウザを開かない
        out_dir2 = os.path.join(self.tmp_dir.name, "reports_no_open")
        opened2 = []
        bg_review.watch_power_log(
            explicit_log_file=log_path,
            base_output=out_dir2 + os.sep,
            lang="ja",
            emit_html=True,
            auto_open=False,
            interval=1.0,
            include_existing=True,
            card_catalog=self.ja_catalog,
            offline=True,
            max_cycles=1,
            sleep_fn=lambda _: None,
            open_fn=opened2.append,
            now_fn=lambda: 100.0,
        )
        self.assertEqual(opened2, [])
        html_files2 = [f for f in os.listdir(out_dir2) if f.endswith(".html")]
        self.assertEqual(len(html_files2), 1)

    def test_watcher_partial_line_and_playstate_fallback(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        base = build_synthetic_power_log()
        # 改行なしの不完全な行を末尾に書く
        partial_tail = "D 10:05:35.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=Test Player#1234 tag=PLAYSTATE value=LOST"
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(base + partial_tail)

        watcher = bg_review.PowerLogWatcher(log_path)
        watcher.scan(now=10.0)
        # まだ改行されていないため playstate_done は False
        self.assertEqual(watcher.get_ready_games(now=30.0, fallback_grace_seconds=5.0), [])

        # 改行が書き込まれると PLAYSTATE=LOST を検知
        with open(log_path, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n")
        watcher.scan(now=40.0)
        # 猶予時間前は未確定
        self.assertEqual(watcher.get_ready_games(now=43.0, fallback_grace_seconds=5.0), [])
        # 猶予時間経過後にフォールバック確定
        ready = watcher.get_ready_games(now=46.0, fallback_grace_seconds=5.0)
        self.assertEqual(len(ready), 1)
        self.assertEqual(ready[0]["bg_index"], 1)

    def test_cli_open_and_watch_argument_handling(self):
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_synthetic_power_log())
        out_html = os.path.join(self.tmp_dir.name, "single.html")

        with mock.patch.object(bg_review, "fetch_card_catalog", return_value=self.ja_catalog), \
             mock.patch.object(bg_review, "open_html_in_browser") as m_open:
            bg_review.main(["--log", log_path, "--offline", "--open", "-o", out_html])
            m_open.assert_called_once_with(out_html)

        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--log", log_path, "--watch", "--interval", "2.5", "--open-delay", "15", "--ai-text", "--offline"])
            m_watch.assert_called_once()
            kwargs = m_watch.call_args.kwargs
            self.assertEqual(kwargs["explicit_log_file"], log_path)
            self.assertEqual(kwargs["interval"], 2.5)
            self.assertEqual(kwargs["open_delay"], 15.0)
            self.assertTrue(kwargs["auto_open"])
            self.assertTrue(kwargs["emit_ai"])

        # --no-open で監視モードの自動オープンを抑止できる
        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--watch", "--no-open", "--offline"])
            self.assertFalse(m_watch.call_args.kwargs["auto_open"])

        # --no-open を付けた単発解析ではブラウザを開かない
        with mock.patch.object(bg_review, "fetch_card_catalog", return_value=self.ja_catalog), \
             mock.patch.object(bg_review, "open_html_in_browser") as m_open:
            bg_review.main(["--log", log_path, "--offline", "--no-open", "-o", out_html])
            m_open.assert_not_called()

        # 指定なしの単発解析もブラウザを開かない
        with mock.patch.object(bg_review, "fetch_card_catalog", return_value=self.ja_catalog), \
             mock.patch.object(bg_review, "open_html_in_browser") as m_open:
            bg_review.main(["--log", log_path, "--offline", "-o", out_html])
            m_open.assert_not_called()

        with self.assertRaises(SystemExit):
            bg_review.main(["--watch", "--interval", "0"])
        with self.assertRaises(SystemExit):
            bg_review.main(["--watch", "--open-delay", "-1"])


    def test_find_latest_power_log_with_explicit_log_dir(self):
        hs_root = os.path.join(self.tmp_dir.name, "CustomDrive", "Hearthstone")
        d1 = os.path.join(hs_root, "Logs", "Hearthstone_2026_02_01_10_00_00")
        d2 = os.path.join(hs_root, "Logs", "Hearthstone_2026_02_02_10_00_00")
        os.makedirs(d1)
        os.makedirs(d2)
        p1 = os.path.join(d1, "Power.log")
        p2 = os.path.join(d2, "Power.log")
        with open(p1, "w", encoding="utf-8") as f:
            f.write("old")
        with open(p2, "w", encoding="utf-8") as f:
            f.write("new")
        os.utime(p1, (1000, 1000))
        os.utime(p2, (2000, 2000))

        # Hearthstone ルート（Logs の親）や Logs 自体を指定しても最新 Power.log を拾える
        self.assertEqual(bg_review.find_latest_power_log(log_dir=hs_root), p2)
        self.assertEqual(bg_review.find_latest_power_log(log_dir=os.path.join(hs_root, "Logs")), p2)

    def test_cli_watch_with_path_argument(self):
        hs_logs = os.path.join(self.tmp_dir.name, "I_Hearthstone", "Logs")
        d1 = os.path.join(hs_logs, "Hearthstone_2026_03_01_00_00_00")
        os.makedirs(d1)
        p1 = os.path.join(d1, "Power.log")
        with open(p1, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_synthetic_power_log())

        # --watch <Logsフォルダ> 形式で log_dir として渡される
        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--watch", hs_logs, "--ai-text", "--offline"])
            m_watch.assert_called_once()
            self.assertIsNone(m_watch.call_args.kwargs["explicit_log_file"])
            self.assertEqual(m_watch.call_args.kwargs["log_dir"], hs_logs)
            self.assertTrue(m_watch.call_args.kwargs["emit_ai"])

        # --watch <Power.logファイル> 形式で explicit_log_file として渡される
        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--watch", p1, "--offline"])
            m_watch.assert_called_once()
            self.assertEqual(m_watch.call_args.kwargs["explicit_log_file"], p1)
            self.assertIsNone(m_watch.call_args.kwargs["log_dir"])

        # --watch のみ（パス省略）で自動検出モードになる
        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--watch", "--ai-text", "--offline"])
            m_watch.assert_called_once()
            self.assertIsNone(m_watch.call_args.kwargs["explicit_log_file"])
            self.assertIsNone(m_watch.call_args.kwargs["log_dir"])
            self.assertTrue(m_watch.call_args.kwargs["emit_ai"])

        # 未作成のディレクトリを --watch に渡した場合は log_dir 扱い（作成待ち）
        future_dir = os.path.join(self.tmp_dir.name, "FutureDrive", "Logs")
        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--watch", future_dir, "--offline"])
            m_watch.assert_called_once()
            self.assertIsNone(m_watch.call_args.kwargs["explicit_log_file"])
            self.assertEqual(m_watch.call_args.kwargs["log_dir"], future_dir)

        # 単発解析モードの --log にディレクトリを渡した場合はエラー
        with self.assertRaises(SystemExit) as cm:
            bg_review.main(["--log", hs_logs, "--offline"])
        self.assertEqual(cm.exception.code, 1)

        # --log と --watch のパス同時指定はエラー
        with self.assertRaises(SystemExit):
            bg_review.main(["--log", p1, "--watch", hs_logs])

        # 位置引数は廃止されているためエラー（終了コード 2）
        with self.assertRaises(SystemExit) as cm:
            bg_review.main([p1, "--offline"])
        self.assertEqual(cm.exception.code, 2)

    def test_find_latest_power_log_from_running_process_and_registry(self):
        proc_root = os.path.join(self.tmp_dir.name, "RunningDrive", "Hearthstone")
        reg_root = os.path.join(self.tmp_dir.name, "RegistryDrive", "Hearthstone")
        proc_dir = os.path.join(proc_root, "Logs", "Hearthstone_2026_04_01_00_00_00")
        reg_dir = os.path.join(reg_root, "Logs", "Hearthstone_2026_04_02_00_00_00")
        os.makedirs(proc_dir)
        os.makedirs(reg_dir)
        proc_log = os.path.join(proc_dir, "Power.log")
        reg_log = os.path.join(reg_dir, "Power.log")
        with open(proc_log, "w", encoding="utf-8") as f:
            f.write("running")
        with open(reg_log, "w", encoding="utf-8") as f:
            f.write("registry")
        os.utime(proc_log, (1000, 1000))
        os.utime(reg_log, (2000, 2000))

        # 起動中プロセスのインストール先が最優先される
        env_clean = {k: v for k, v in os.environ.items() if k != "HEARTHSTONE_LOG_DIR"}
        with mock.patch.dict(os.environ, env_clean, clear=True),              mock.patch.object(bg_review, "_detect_running_hearthstone_dirs", return_value=[proc_root]),              mock.patch.object(bg_review, "_detect_hearthstone_install_dirs_from_registry", return_value=[reg_root]):
            self.assertEqual(bg_review.find_latest_power_log(), proc_log)

        # 未起動時はレジストリのインストール先へフォールバックする
        with mock.patch.dict(os.environ, env_clean, clear=True),              mock.patch.object(bg_review, "_detect_running_hearthstone_dirs", return_value=[]),              mock.patch.object(bg_review, "_detect_hearthstone_install_dirs_from_registry", return_value=[reg_root]):
            self.assertEqual(bg_review.find_latest_power_log(), reg_log)

        # HEARTHSTONE_LOG_DIR が明示されている場合は起動中プロセスより優先
        with mock.patch.dict(os.environ, {"HEARTHSTONE_LOG_DIR": reg_root}),              mock.patch.object(bg_review, "_detect_running_hearthstone_dirs", return_value=[proc_root]):
            self.assertEqual(bg_review.find_latest_power_log(), reg_log)

    def test_watch_discovers_log_when_hearthstone_process_starts_later(self):
        hs_root = os.path.join(self.tmp_dir.name, "LateStartDrive", "Hearthstone")
        hs_log_dir = os.path.join(hs_root, "Logs", "Hearthstone_2026_04_05_12_00_00")
        os.makedirs(hs_log_dir)
        late_log = os.path.join(hs_log_dir, "Power.log")
        out_base = os.path.join(self.tmp_dir.name, "reports_late", "bg_review.html")

        # 最初は未起動（空）、2回目のポーリングでプロセス起動＋ログ作成される想定
        call_state = {"n": 0}

        def fake_detect_running():
            call_state["n"] += 1
            if call_state["n"] == 1:
                return []
            if not os.path.exists(late_log):
                with open(late_log, "w", encoding="utf-8", newline="\n") as f:
                    f.write(_make_completed_bg_game_log(playstate="WON"))
            return [hs_root]

        opened = []
        env_clean = {k: v for k, v in os.environ.items() if k != "HEARTHSTONE_LOG_DIR"}
        with mock.patch.dict(os.environ, env_clean, clear=True),              mock.patch.object(bg_review, "_detect_running_hearthstone_dirs", side_effect=fake_detect_running),              mock.patch.object(bg_review, "_detect_hearthstone_install_dirs_from_registry", return_value=[]),              mock.patch.object(bg_review, "_collect_unique_power_logs", side_effect=lambda dirs: bg_review._collect_power_logs_in_dir(dirs[0]) if dirs == [hs_root] else []):
            bg_review.watch_power_log(
                base_output=out_base,
                lang="ja",
                emit_html=True,
                emit_ai=False,
                auto_open=True,
                interval=1.0,
                include_existing=False,
                card_catalog=self.ja_catalog,
                offline=True,
                max_cycles=2,
                sleep_fn=lambda _: None,
                open_fn=lambda p: opened.append(p),
                now_fn=lambda: 100.0,
            )

        self.assertEqual(len(opened), 1)
        self.assertTrue(os.path.exists(opened[0]))

    def test_cli_no_args_defaults_to_watch_mode(self):
        with mock.patch.object(bg_review, "watch_power_log") as m_watch_no_args:
            bg_review.main([])
            m_watch_no_args.assert_called_once()
            no_args_kwargs = m_watch_no_args.call_args.kwargs

        with mock.patch.object(bg_review, "watch_power_log") as m_watch_explicit:
            bg_review.main(["--watch"])
            m_watch_explicit.assert_called_once()
            explicit_kwargs = m_watch_explicit.call_args.kwargs

        # 引数なし実行は --watch と完全に同じ引数で watch_power_log を呼ぶ
        self.assertEqual(no_args_kwargs, explicit_kwargs)
        self.assertIsNone(no_args_kwargs["explicit_log_file"])
        self.assertIsNone(no_args_kwargs["log_dir"])
        self.assertTrue(no_args_kwargs["auto_open"])

        # オプション付き実行（例: --offline のみ）は従来通り単発解析モード
        log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_synthetic_power_log())
        out_html = os.path.join(self.tmp_dir.name, "oneshot.html")
        with mock.patch.object(bg_review, "watch_power_log") as m_watch,              mock.patch.object(bg_review, "find_latest_power_log", return_value=log_path),              mock.patch.object(bg_review, "fetch_card_catalog", return_value=self.ja_catalog):
            bg_review.main(["--offline", "-o", out_html])
            m_watch.assert_not_called()
            self.assertTrue(os.path.isfile(out_html))



class TestCombatReplay(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.ja_catalog = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_JA, lang="ja")
        self.en_catalog = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _build_combat_replay_log(self):
        lines = [
            "D 12:00:00.000 GameState.DebugPrintPower() - CREATE_GAME",
            "D 12:00:00.001 GameState.DebugPrintPower() -     Player EntityID=2 PlayerID=1 GameAccountId=[hi=1 lo=12345]",
            "D 12:00:00.002 GameState.DebugPrintPower() -     Player EntityID=3 PlayerID=2 GameAccountId=[hi=0 lo=0]",
            "D 12:00:00.003 GameState.DebugPrintGame() - PlayerID=1, PlayerName=TestPlayer#1234",
            "D 12:00:00.004 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
            "D 12:00:00.005 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_43",
            "D 12:00:00.006 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:00.007 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.008 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:00.009 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:00.010 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=HERO_ENTITY value=10",
            "D 12:00:00.011 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=20 CardID=TB_BaconShopBob",
            "D 12:00:00.012 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:00.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.014 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            # Turn 1 Recruit
            "D 12:00:01.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=1",
            "D 12:00:01.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TURN value=1",
            "D 12:00:01.002 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=101 CardID=BG_Minion_01",
            "D 12:00:01.003 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.004 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:01.005 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.006 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:01.007 GameState.DebugPrintPower() -     tag=ATK value=4",
            "D 12:00:01.008 GameState.DebugPrintPower() -     tag=HEALTH value=5",
            "D 12:00:01.009 GameState.DebugPrintPower() -     tag=DIVINE_SHIELD value=1",
            "D 12:00:01.010 GameState.DebugPrintPower() -     tag=TAUNT value=1",
            "D 12:00:01.011 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
            # Combat starts
            "D 12:00:02.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=0",
            "D 12:00:02.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=2",
            "D 12:00:02.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=20 tag=ZONE value=SETASIDE",
            "D 12:00:02.003 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=30 CardID=BG28_HERO_801",
            "D 12:00:02.004 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.005 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:02.006 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.007 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:02.008 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=201 CardID=BG_Minion_03",
            "D 12:00:02.009 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.010 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.011 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.012 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:02.013 GameState.DebugPrintPower() -     tag=ATK value=2",
            "D 12:00:02.014 GameState.DebugPrintPower() -     tag=HEALTH value=2",
            "D 12:00:02.015 GameState.DebugPrintPower() -     tag=REBORN value=1",
            "D 12:00:02.016 GameState.DebugPrintPower() -     tag=VENOMOUS value=1",
            "D 12:00:02.017 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_START",
            # Start of Combat buff (+1/+1 to my minion 101)
            "D 12:00:02.050 GameState.DebugPrintPower() - TAG_CHANGE Entity=101 tag=ATK value=5",
            "D 12:00:02.051 GameState.DebugPrintPower() - TAG_CHANGE Entity=101 tag=HEALTH value=6",
            # Attack 1: My 101 attacks Opp 201 -> shield pop on 101, 201 takes 5 dmg and dies, Reborn summons 202 (2/1)
            "D 12:00:02.100 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=[entityName=地霊術師 id=101 zone=PLAY zonePos=1 cardId=BG_Minion_01 player=1]",
            "D 12:00:02.101 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_ATTACKER value=101",
            "D 12:00:02.102 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_DEFENDER value=201",
            "D 12:00:02.103 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=ATTACKING value=1",
            "D 12:00:02.104 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DEFENDING value=1",
            "D 12:00:02.105 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=DIVINE_SHIELD value=0",
            "D 12:00:02.106 GameState.DebugPrintPower() -     META_DATA - Meta=DAMAGE Data=5 InfoCount=1",
            "D 12:00:02.107 GameState.DebugPrintPower() -         Info[0] = [entityName=スカル id=201 zone=PLAY zonePos=1 cardId=BG_Minion_03 player=2]",
            "D 12:00:02.108 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DAMAGE value=5",
            "D 12:00:02.109 GameState.DebugPrintPower() - BLOCK_END",
            "D 12:00:02.110 GameState.DebugPrintPower() - BLOCK_START BlockType=DEATHS Entity=GameEntity",
            "D 12:00:02.111 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=ZONE value=GRAVEYARD",
            "D 12:00:02.112 GameState.DebugPrintPower() -     FULL_ENTITY - Creating ID=202 CardID=BG_Minion_03",
            "D 12:00:02.113 GameState.DebugPrintPower() -         tag=CONTROLLER value=2",
            "D 12:00:02.114 GameState.DebugPrintPower() -         tag=CARDTYPE value=MINION",
            "D 12:00:02.115 GameState.DebugPrintPower() -         tag=ZONE value=PLAY",
            "D 12:00:02.116 GameState.DebugPrintPower() -         tag=ZONE_POSITION value=1",
            "D 12:00:02.117 GameState.DebugPrintPower() -         tag=ATK value=2",
            "D 12:00:02.118 GameState.DebugPrintPower() -         tag=HEALTH value=1",
            "D 12:00:02.119 GameState.DebugPrintPower() - BLOCK_END",
            # Attack 2: Opp 202 attacks My 101 -> 202 dies, 101 takes 2 dmg and survives
            "D 12:00:02.200 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=202",
            "D 12:00:02.201 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_ATTACKER value=202",
            "D 12:00:02.202 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_DEFENDER value=101",
            "D 12:00:02.203 GameState.DebugPrintPower() -     TAG_CHANGE Entity=202 tag=ATTACKING value=1",
            "D 12:00:02.204 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=DEFENDING value=1",
            "D 12:00:02.205 GameState.DebugPrintPower() -     META_DATA - Meta=DAMAGE Data=2 InfoCount=1",
            "D 12:00:02.206 GameState.DebugPrintPower() -         Info[0] = 101",
            "D 12:00:02.207 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=DAMAGE value=2",
            "D 12:00:02.208 GameState.DebugPrintPower() -     META_DATA - Meta=DAMAGE Data=5 InfoCount=1",
            "D 12:00:02.209 GameState.DebugPrintPower() -         Info[0] = 202",
            "D 12:00:02.210 GameState.DebugPrintPower() -     TAG_CHANGE Entity=202 tag=DAMAGE value=5",
            "D 12:00:02.211 GameState.DebugPrintPower() - BLOCK_END",
            "D 12:00:02.212 GameState.DebugPrintPower() - BLOCK_START BlockType=DEATHS Entity=GameEntity",
            "D 12:00:02.213 GameState.DebugPrintPower() -     TAG_CHANGE Entity=202 tag=ZONE value=GRAVEYARD",
            "D 12:00:02.214 GameState.DebugPrintPower() - BLOCK_END",
            # Hero final strike (ME deals 3)
            "D 12:00:02.300 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=[entityName=ブラン id=10 zone=PLAY zonePos=0 cardId=TB_BaconShop_HERO_43 player=1]",
            "D 12:00:02.301 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_ATTACKER value=10",
            "D 12:00:02.302 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_DEFENDER value=30",
            "D 12:00:02.303 GameState.DebugPrintPower() -     TAG_CHANGE Entity=10 tag=ATTACKING value=1",
            "D 12:00:02.304 GameState.DebugPrintPower() -     TAG_CHANGE Entity=30 tag=DEFENDING value=1",
            "D 12:00:02.305 GameState.DebugPrintPower() -     TAG_CHANGE Entity=30 tag=PREDAMAGE value=3",
            "D 12:00:02.306 GameState.DebugPrintPower() - BLOCK_END",
            # Teardown: Bob returns & visual state returns to 1 (must NOT pollute replay board)
            "D 12:00:02.400 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=1",
            "D 12:00:02.401 GameState.DebugPrintPower() - TAG_CHANGE Entity=20 tag=ZONE value=PLAY",
            "D 12:00:02.402 GameState.DebugPrintPower() - TAG_CHANGE Entity=101 tag=ZONE value=SETASIDE",
            "D 12:00:02.403 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_END",
            "D 12:00:02.500 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=PLAYSTATE value=WON",
            "D 12:00:02.501 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE",
        ]
        return "\n".join(lines) + "\n"

    def test_parse_and_render_combat_replay_ja_and_en(self):
        log_path = os.path.join(self.tmp_dir.name, "combat_replay.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(self._build_combat_replay_log())

        games = bg_review.parse_power_log(log_path)
        self.assertEqual(len(games), 1)
        combat = games[0]["turns"][1]["combat"]
        self.assertEqual(combat["result"], "WIN")
        self.assertEqual(combat["damage"], 3)

        replay = combat["replay"]
        self.assertIsNotNone(replay)
        kinds = [s["kind"] for s in replay["steps"]]
        self.assertEqual(kinds, ["start", "soc", "attack", "attack", "hero_attack"])

        # Start board preserves Taunt/DS and Reborn/Venomous
        self.assertEqual(replay["steps"][0]["my"][0]["t"], 1)
        self.assertEqual(replay["steps"][0]["my"][0]["ds"], 1)
        self.assertEqual(replay["steps"][0]["opp"][0]["rb"], 1)
        self.assertEqual(replay["steps"][0]["opp"][0]["vn"], 1)

        # SoC step reflects +1/+1 buff
        self.assertEqual(replay["steps"][1]["my"][0]["atk"], 5)
        self.assertEqual(replay["steps"][1]["my"][0]["hp"], 6)

        # Attack 1: shield pop on 101, 201 died, Reborn token 202 summoned
        atk1 = replay["steps"][2]
        self.assertEqual(atk1["attacker"], "101")
        self.assertEqual(atk1["defender"], "201")
        self.assertEqual(atk1["shields"], ["101"])
        self.assertEqual([d["id"] for d in atk1["died"]], ["201"])
        self.assertEqual([s["id"] for s in atk1["summoned"]], ["202"])
        self.assertEqual(atk1["myAfter"][0]["ds"], 0)

        # Attack 2 & hero_attack: 101 survives at 4 HP and is NOT wiped by teardown
        hero_step = replay["steps"][4]
        self.assertEqual(hero_step["side"], "ME")
        self.assertEqual(hero_step["dmg"], 3)
        self.assertEqual(len(hero_step["my"]), 1)
        self.assertEqual(hero_step["my"][0]["hp"], 4)
        self.assertEqual(len(hero_step["opp"]), 0)

        # HTML generation (JA & EN, plus multi-game key test)
        ja_html_path = os.path.join(self.tmp_dir.name, "replay_ja.html")
        en_html_path = os.path.join(self.tmp_dir.name, "replay_en.html")
        bg_review.generate_html(games, ja_html_path, card_catalog=self.ja_catalog, lang="ja", offline=True)
        bg_review.generate_html(
            [games[0], games[0]],
            en_html_path,
            card_catalog=self.en_catalog,
            game_numbers=[1, 2],
            lang="en",
            offline=True,
        )

        with open(ja_html_path, encoding="utf-8") as f:
            ja_doc = f.read()
        self.assertIn("data-replay-key='1-1'", ja_doc)
        self.assertIn("▶ 戦闘を再現（2手）", ja_doc)
        self.assertIn("id='combat-replay-modal'", ja_doc)
        self.assertIn("rcard-taunt-crest", ja_doc)
        self.assertIn("has-reborn", ja_doc)

        with open(en_html_path, encoding="utf-8") as f:
            en_doc = f.read()
        self.assertIn("data-replay-key='1-1'", en_doc)
        self.assertIn("data-replay-key='2-1'", en_doc)
        self.assertIn("▶ Replay Combat (2)", en_doc)
        # Catalog-localized EN minion name inside combat replay JSON
        self.assertIn("Razorfen Geomancer", en_doc)
        self.assertIn("Scarlet Skull", en_doc)

        # AI text generation remains unaffected (no replay metadata leaked)
        ai_path = os.path.join(self.tmp_dir.name, "replay_ai.md")
        bg_review.generate_ai_text(games, ai_path, card_catalog=self.ja_catalog, lang="ja")
        with open(ai_path, encoding="utf-8") as f:
            ai_doc = f.read()
        self.assertIn("戦闘: 勝利(+3)", ai_doc)
        self.assertNotIn("combat-replay", ai_doc)

    def test_avenge_damage_kill_shield_pop_chain_and_render(self):
        lines = [
            "D 12:00:00.000 GameState.DebugPrintPower() - CREATE_GAME",
            "D 12:00:00.001 GameState.DebugPrintPower() -     Player EntityID=2 PlayerID=1 GameAccountId=[hi=1 lo=12345]",
            "D 12:00:00.002 GameState.DebugPrintPower() -     Player EntityID=3 PlayerID=2 GameAccountId=[hi=0 lo=0]",
            "D 12:00:00.003 GameState.DebugPrintGame() - PlayerID=1, PlayerName=TestPlayer#1234",
            "D 12:00:00.004 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
            "D 12:00:00.005 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_43",
            "D 12:00:00.006 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:00.007 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.008 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:00.009 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:00.010 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=HERO_ENTITY value=10",
            "D 12:00:00.011 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=20 CardID=TB_BaconShopBob",
            "D 12:00:00.012 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:00.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.014 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            # Turn 1 Recruit
            "D 12:00:01.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=1",
            "D 12:00:01.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TURN value=1",
            "D 12:00:01.002 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=101 CardID=BG_Minion_01",
            "D 12:00:01.003 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.004 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:01.005 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.006 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:01.007 GameState.DebugPrintPower() -     tag=ATK value=2",
            "D 12:00:01.008 GameState.DebugPrintPower() -     tag=HEALTH value=2",
            "D 12:00:01.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=102 CardID=BG37_510",
            "D 12:00:01.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.012 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:01.013 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.014 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=2",
            "D 12:00:01.015 GameState.DebugPrintPower() -     tag=ATK value=80",
            "D 12:00:01.016 GameState.DebugPrintPower() -     tag=HEALTH value=45",
            "D 12:00:01.017 GameState.DebugPrintPower() -     tag=DIVINE_SHIELD value=1",
            "D 12:00:01.018 GameState.DebugPrintPower() -     tag=AVENGE value=1",
            "D 12:00:01.020 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
            # Combat starts
            "D 12:00:02.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=0",
            "D 12:00:02.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=2",
            "D 12:00:02.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=20 tag=ZONE value=SETASIDE",
            "D 12:00:02.003 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=30 CardID=BG28_HERO_801",
            "D 12:00:02.004 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.005 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:02.006 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.007 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            # Opp 201 (10/10 DS), Opp 202 (50/60 Reborn), Opp 203 (Mechano-Tank BG21_023, no AVENGE tag)
            "D 12:00:02.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=201 CardID=BG_Minion_03",
            "D 12:00:02.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.012 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.013 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.014 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:02.015 GameState.DebugPrintPower() -     tag=ATK value=10",
            "D 12:00:02.016 GameState.DebugPrintPower() -     tag=HEALTH value=10",
            "D 12:00:02.017 GameState.DebugPrintPower() -     tag=DIVINE_SHIELD value=1",
            "D 12:00:02.020 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=202 CardID=BG_Minion_04",
            "D 12:00:02.021 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.022 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.023 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.024 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=2",
            "D 12:00:02.025 GameState.DebugPrintPower() -     tag=ATK value=50",
            "D 12:00:02.026 GameState.DebugPrintPower() -     tag=HEALTH value=60",
            "D 12:00:02.027 GameState.DebugPrintPower() -     tag=REBORN value=1",
            "D 12:00:02.030 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=203 CardID=BG21_023",
            "D 12:00:02.031 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.032 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.033 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.034 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=3",
            "D 12:00:02.035 GameState.DebugPrintPower() -     tag=ATK value=5",
            "D 12:00:02.036 GameState.DebugPrintPower() -     tag=HEALTH value=5",
            "D 12:00:02.040 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_START",
            # Attack 1: My 101 attacks Opp 201 -> 201 loses DS, 101 takes 10 and dies
            "D 12:00:02.100 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=[entityName=地霊術師 id=101 zone=PLAY zonePos=1 cardId=BG_Minion_01 player=1]",
            "D 12:00:02.101 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_ATTACKER value=101",
            "D 12:00:02.102 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_DEFENDER value=201",
            "D 12:00:02.103 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=ATTACKING value=1",
            "D 12:00:02.104 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DEFENDING value=1",
            "D 12:00:02.105 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DIVINE_SHIELD value=0",
            "D 12:00:02.106 GameState.DebugPrintPower() -     META_DATA - Meta=DAMAGE Data=10 InfoCount=1",
            "D 12:00:02.107 GameState.DebugPrintPower() -         Info[0] = 101",
            "D 12:00:02.108 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=DAMAGE value=10",
            "D 12:00:02.109 GameState.DebugPrintPower() - BLOCK_END",
            # DEATHS #1: 101 dies -> My Merciless Warden (102) triggers Avenge and blasts Opp 202 for 80
            "D 12:00:02.110 GameState.DebugPrintPower() - BLOCK_START BlockType=DEATHS Entity=GameEntity",
            "D 12:00:02.111 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=ZONE value=GRAVEYARD",
            "D 12:00:02.112 GameState.DebugPrintPower() -     BLOCK_START BlockType=TRIGGER Entity=[entityName=無慈悲なウォーデン id=102 zone=PLAY zonePos=1 cardId=BG37_510 player=1] EffectCardId= EffectIndex=0 Target=0 SubOption=-1 TriggerKeyword=AVENGE",
            "D 12:00:02.113 GameState.DebugPrintPower() -         TAG_CHANGE Entity=202 tag=PREDAMAGE value=80",
            "D 12:00:02.114 GameState.DebugPrintPower() -         TAG_CHANGE Entity=202 tag=PREDAMAGE value=0",
            "D 12:00:02.115 GameState.DebugPrintPower() -         META_DATA - Meta=DAMAGE Data=80 InfoCount=1",
            "D 12:00:02.116 GameState.DebugPrintPower() -             Info[0] = [entityName=敵ボス id=202 zone=PLAY zonePos=2 cardId=BG_Minion_04 player=2]",
            "D 12:00:02.117 GameState.DebugPrintPower() -         TAG_CHANGE Entity=202 tag=DAMAGE value=80",
            "D 12:00:02.118 GameState.DebugPrintPower() -     BLOCK_END",
            "D 12:00:02.119 GameState.DebugPrintPower() - BLOCK_END",
            # DEATHS #2: 202 dies & Reborn spawns 204 (50/1) -> Opp Mechano-Tank (203) triggers with TriggerKeyword=TAG_NOT_SET and pops Warden 102's Divine Shield
            "D 12:00:02.120 GameState.DebugPrintPower() - BLOCK_START BlockType=DEATHS Entity=GameEntity",
            "D 12:00:02.121 GameState.DebugPrintPower() -     TAG_CHANGE Entity=202 tag=ZONE value=GRAVEYARD",
            "D 12:00:02.122 GameState.DebugPrintPower() -     FULL_ENTITY - Creating ID=204 CardID=BG_Minion_04",
            "D 12:00:02.123 GameState.DebugPrintPower() -         tag=CONTROLLER value=2",
            "D 12:00:02.124 GameState.DebugPrintPower() -         tag=CARDTYPE value=MINION",
            "D 12:00:02.125 GameState.DebugPrintPower() -         tag=ZONE value=PLAY",
            "D 12:00:02.126 GameState.DebugPrintPower() -         tag=ZONE_POSITION value=2",
            "D 12:00:02.127 GameState.DebugPrintPower() -         tag=ATK value=50",
            "D 12:00:02.128 GameState.DebugPrintPower() -         tag=HEALTH value=1",
            "D 12:00:02.129 GameState.DebugPrintPower() -     BLOCK_START BlockType=TRIGGER Entity=[entityName=メカーノ戦車 id=203 zone=PLAY zonePos=3 cardId=BG21_023 player=2] EffectCardId= EffectIndex=0 Target=0 SubOption=-1 TriggerKeyword=TAG_NOT_SET",
            "D 12:00:02.130 GameState.DebugPrintPower() -         TAG_CHANGE Entity=102 tag=PREDAMAGE value=5",
            "D 12:00:02.131 GameState.DebugPrintPower() -         TAG_CHANGE Entity=102 tag=DIVINE_SHIELD value=0",
            "D 12:00:02.132 GameState.DebugPrintPower() -         TAG_CHANGE Entity=102 tag=PREDAMAGE value=0",
            "D 12:00:02.133 GameState.DebugPrintPower() -     BLOCK_END",
            "D 12:00:02.134 GameState.DebugPrintPower() - BLOCK_END",
            # Teardown
            "D 12:00:02.400 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=1",
            "D 12:00:02.401 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_END",
            "D 12:00:02.500 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=PLAYSTATE value=WON",
            "D 12:00:02.501 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE",
        ]
        log_path = os.path.join(self.tmp_dir.name, "avenge_replay.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")

        games = bg_review.parse_power_log(log_path)
        replay = games[0]["turns"][1]["combat"]["replay"]
        self.assertIsNotNone(replay)
        kinds = [s["kind"] for s in replay["steps"]]
        self.assertEqual(kinds, ["start", "attack", "effect_damage", "effect_damage"])

        # Step 1 (attack): 101 died, 202 is still alive before Warden triggers
        atk1 = replay["steps"][1]
        self.assertEqual([d["id"] for d in atk1["died"]], ["101"])
        self.assertEqual([m["id"] for m in atk1["oppAfter"]], ["201", "202", "203"])

        # Step 2 (My Warden Avenge -> kills 202, Reborn spawns 204)
        eff1 = replay["steps"][2]
        self.assertEqual(eff1["triggerType"], "avenge")
        self.assertEqual(eff1["side"], "ME")
        self.assertEqual(eff1["source"], "102")
        self.assertEqual(eff1["sCid"], "BG37_510")
        self.assertEqual(eff1["damages"], [{"id": "202", "dmg": 80, "side": "OPP"}])
        self.assertEqual([d["id"] for d in eff1["died"]], ["202"])
        self.assertEqual([s["id"] for s in eff1["summoned"]], ["204"])
        self.assertEqual([m["id"] for m in eff1["oppAfter"]], ["201", "204", "203"])

        # Step 3 (Opp Mechano-Tank -> pops Warden 102's Divine Shield; raw triggerType is "effect")
        eff2 = replay["steps"][3]
        self.assertEqual(eff2["triggerType"], "effect")
        self.assertEqual(eff2["side"], "OPP")
        self.assertEqual(eff2["source"], "203")
        self.assertEqual(eff2["damages"], [])
        self.assertEqual(eff2["shields"], ["102"])
        self.assertEqual(len(eff2["targets"]), 1)
        self.assertTrue(eff2["targets"][0]["shield"])
        self.assertEqual(eff2["myAfter"][0]["ds"], 0)

        # Localization upgrades Mechano-Tank's triggerType to "avenge" via catalog text
        ja_cat = bg_review._build_catalog_from_cards(
            [
                {"id": "TB_BaconShop_HERO_43", "dbfId": 1, "name": "ブラン", "type": "HERO"},
                {"id": "BG28_HERO_801", "dbfId": 2, "name": "スネークアイ", "type": "HERO"},
                {"id": "BG_Minion_01", "dbfId": 10, "name": "地霊術師", "type": "MINION"},
                {"id": "BG_Minion_03", "dbfId": 11, "name": "スカル", "type": "MINION"},
                {"id": "BG_Minion_04", "dbfId": 12, "name": "敵ボス", "type": "MINION"},
                {
                    "id": "BG37_510",
                    "dbfId": 13,
                    "name": "無慈悲なウォーデン",
                    "text": "仇討（4）:最も体力が高い敵のミニオンに、このミニオンの攻撃力に等しいダメージを与える。",
                    "type": "MINION",
                },
                {
                    "id": "BG21_023",
                    "dbfId": 14,
                    "name": "メカーノ戦車",
                    "text": "仇討（2）:最も体力が高い敵のミニオンに5ダメージを与える。",
                    "type": "MINION",
                },
            ],
            lang="ja",
        )
        en_cat = bg_review._build_catalog_from_cards(
            [
                {"id": "TB_BaconShop_HERO_43", "dbfId": 1, "name": "Dinotamer Brann", "type": "HERO"},
                {"id": "BG28_HERO_801", "dbfId": 2, "name": "Snake Eyes", "type": "HERO"},
                {"id": "BG_Minion_01", "dbfId": 10, "name": "Geomancer", "type": "MINION"},
                {"id": "BG_Minion_03", "dbfId": 11, "name": "Skull", "type": "MINION"},
                {"id": "BG_Minion_04", "dbfId": 12, "name": "Enemy Boss", "type": "MINION"},
                {
                    "id": "BG37_510",
                    "dbfId": 13,
                    "name": "Merciless Warden",
                    "text": "Avenge (4): Deal damage equal to this minion's Attack to the highest-Health enemy minion.",
                    "type": "MINION",
                },
                {
                    "id": "BG21_023",
                    "dbfId": 14,
                    "name": "Mechano-Tank",
                    "text": "Avenge (2): Deal 5 damage to the highest-Health enemy minion.",
                    "type": "MINION",
                },
            ],
            lang="en",
        )

        loc_ja = bg_review.localize_combat_replay(replay, 1, 1, ja_cat["by_card_id"], "不明")
        loc_en = bg_review.localize_combat_replay(replay, 1, 1, en_cat["by_card_id"], "Unknown")
        self.assertEqual(loc_ja["steps"][3]["triggerType"], "avenge")
        self.assertEqual(loc_en["steps"][3]["triggerType"], "avenge")
        self.assertEqual(loc_en["steps"][2]["sName"], "Merciless Warden")
        self.assertEqual(loc_en["steps"][3]["sName"], "Mechano-Tank")

        # HTML generation embeds effect_damage step + projectile animation JS/CSS
        ja_html = os.path.join(self.tmp_dir.name, "avenge_ja.html")
        en_html = os.path.join(self.tmp_dir.name, "avenge_en.html")
        bg_review.generate_html(games, ja_html, card_catalog=ja_cat, lang="ja", offline=True)
        bg_review.generate_html(games, en_html, card_catalog=en_cat, lang="en", offline=True)
        with open(ja_html, encoding="utf-8") as f:
            ja_doc = f.read()
        self.assertIn('"kind":"effect_damage"', ja_doc)
        self.assertIn('"triggerType":"avenge"', ja_doc)
        self.assertIn("animateEffectProjectiles", ja_doc)
        self.assertIn("⚡ 仇討ち", ja_doc)
        self.assertIn("無慈悲なウォーデン", ja_doc)

        with open(en_html, encoding="utf-8") as f:
            en_doc = f.read()
        self.assertIn("⚡ Avenge", en_doc)
        self.assertIn("Merciless Warden", en_doc)
        self.assertIn("Mechano-Tank", en_doc)

    def test_avenge_damage_enchantment_source_and_tag_damage_fallback(self):
        lines = [
            "D 12:00:00.000 GameState.DebugPrintPower() - CREATE_GAME",
            "D 12:00:00.001 GameState.DebugPrintPower() -     Player EntityID=2 PlayerID=1 GameAccountId=[hi=1 lo=12345]",
            "D 12:00:00.002 GameState.DebugPrintPower() -     Player EntityID=3 PlayerID=2 GameAccountId=[hi=0 lo=0]",
            "D 12:00:00.003 GameState.DebugPrintGame() - PlayerID=1, PlayerName=TestPlayer#1234",
            "D 12:00:00.004 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
            "D 12:00:00.005 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_43",
            "D 12:00:00.006 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:00.007 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.008 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:00.009 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:00.010 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=HERO_ENTITY value=10",
            "D 12:00:00.011 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=20 CardID=TB_BaconShopBob",
            "D 12:00:00.012 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:00.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.014 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=1",
            "D 12:00:01.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TURN value=1",
            "D 12:00:01.002 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=102 CardID=BG37_510",
            "D 12:00:01.003 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.004 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:01.005 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.006 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:01.007 GameState.DebugPrintPower() -     tag=ATK value=30",
            "D 12:00:01.008 GameState.DebugPrintPower() -     tag=HEALTH value=20",
            "D 12:00:01.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=150 CardID=BG37_510e",
            "D 12:00:01.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.012 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:01.013 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.014 GameState.DebugPrintPower() -     tag=ATTACHED value=102",
            "D 12:00:01.015 GameState.DebugPrintPower() -     tag=AVENGE_CURRENT value=1",
            "D 12:00:01.020 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
            # Combat
            "D 12:00:02.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=0",
            "D 12:00:02.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=2",
            "D 12:00:02.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=20 tag=ZONE value=SETASIDE",
            "D 12:00:02.003 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=30 CardID=BG28_HERO_801",
            "D 12:00:02.004 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.005 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:02.006 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.007 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:02.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=201 CardID=BG_Minion_03",
            "D 12:00:02.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.012 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.013 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.014 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:02.015 GameState.DebugPrintPower() -     tag=ATK value=10",
            "D 12:00:02.016 GameState.DebugPrintPower() -     tag=HEALTH value=50",
            "D 12:00:02.020 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_START",
            # Enchantment-sourced trigger using TAG_CHANGE DAMAGE fallback (no META_DATA)
            "D 12:00:02.100 GameState.DebugPrintPower() - BLOCK_START BlockType=TRIGGER Entity=150 TriggerKeyword=TAG_NOT_SET",
            "D 12:00:02.101 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DAMAGE value=30",
            "D 12:00:02.102 GameState.DebugPrintPower() - BLOCK_END",
            "D 12:00:02.400 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=1",
            "D 12:00:02.401 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_END",
            "D 12:00:02.500 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=PLAYSTATE value=WON",
            "D 12:00:02.501 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE",
        ]
        log_path = os.path.join(self.tmp_dir.name, "avenge_ench.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")

        games = bg_review.parse_power_log(log_path)
        replay = games[0]["turns"][1]["combat"]["replay"]
        self.assertEqual([s["kind"] for s in replay["steps"]], ["start", "effect_damage"])
        eff = replay["steps"][1]
        self.assertEqual(eff["triggerType"], "avenge")
        self.assertEqual(eff["source"], "102")
        self.assertEqual(eff["sCid"], "BG37_510")
        self.assertEqual(eff["damages"], [{"id": "201", "dmg": 30, "side": "OPP"}])
        self.assertEqual(eff["oppAfter"][0]["hp"], 20)



class TestTavernBuffDisplay(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        cards_ja = [
            {"id": "TB_BaconShop_HERO_49", "dbfId": 1, "name": "マイエヴ", "type": "HERO"},
            {"id": "BG20_100", "dbfId": 10, "name": "レイザーフェンの地術師", "type": "MINION", "techLevel": 1, "attack": 3, "health": 1},
            {"id": "BG25_022", "dbfId": 11, "name": "スカーレット・スカル", "type": "MINION", "techLevel": 2, "attack": 2, "health": 1},
        ]
        cards_en = [
            {"id": "TB_BaconShop_HERO_49", "dbfId": 1, "name": "Maiev", "type": "HERO"},
            {"id": "BG20_100", "dbfId": 10, "name": "Razorfen Geomancer", "type": "MINION", "techLevel": 1, "attack": 3, "health": 1},
            {"id": "BG25_022", "dbfId": 11, "name": "Scarlet Skull", "type": "MINION", "techLevel": 2, "attack": 2, "health": 1},
        ]
        self.ja_catalog = bg_review._build_catalog_from_cards(cards_ja, lang="ja")
        self.en_catalog = bg_review._build_catalog_from_cards(cards_en, lang="en")

    def _build_log(self):
        lines = [
            "D 10:00:00.0000000 GameState.DebugPrintPower() - CREATE_GAME",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -     Player EntityID=2 PlayerID=1 GameAccountId=[hi=144 lo=999]",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -     Player EntityID=3 PlayerID=9 GameAccountId=[hi=0 lo=0]",
            "D 10:00:00.0000000 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
            "D 10:00:00.0000000 GameState.DebugPrintGame() - PlayerID=1, PlayerName=TestPlayer#1234",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -     FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_49",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -         tag=CONTROLLER value=1",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -         tag=ZONE value=PLAY",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -         tag=CARDTYPE value=HERO",
            "D 10:00:00.0000000 GameState.DebugPrintPower() -         tag=HEALTH value=30",
            "D 10:00:00.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=HERO_ENTITY value=10",
            # Turn 1 Recruit
            "D 10:00:01.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=1",
            "D 10:00:01.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TURN value=1",
            "D 10:00:01.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=RESOURCES value=10",
            # Roll 0 initial shop (no buffs yet)
            "D 10:00:02.0000000 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=100 CardID=BG20_100",
            "D 10:00:02.0000000 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 10:00:02.0000000 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 10:00:02.0000000 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            # Reroll -> Roll 1 (still no buffs at start)
            "D 10:00:03.0000000 GameState.DebugPrintPower() - BLOCK_START BlockType=PLAY Entity=[entityName=Refresh id=50 zone=PLAY zonePos=0 cardId=TB_BaconShop_8p_Reroll_Button player=1]",
            "D 10:00:03.0000000 GameState.DebugPrintPower() -     TAG_CHANGE Entity=100 tag=ZONE value=REMOVEDFROMGAME",
            "D 10:00:03.0000000 GameState.DebugPrintPower() -     FULL_ENTITY - Creating ID=101 CardID=BG25_022",
            "D 10:00:03.0000000 GameState.DebugPrintPower() -         tag=CONTROLLER value=9",
            "D 10:00:03.0000000 GameState.DebugPrintPower() -         tag=ZONE value=PLAY",
            "D 10:00:03.0000000 GameState.DebugPrintPower() -         tag=CARDTYPE value=MINION",
            "D 10:00:03.0000000 GameState.DebugPrintPower() - BLOCK_END",
            # Mid-Roll 1: BG_ShopBuff +4/+4, BG_ShopBuff_Elemental +2/+2, Tavern Spell +1/+3
            "D 10:00:04.0000000 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=500 CardID=",
            "D 10:00:04.0000000 GameState.DebugPrintPower() -     tag=ZONE value=SETASIDE",
            "D 10:00:04.0000000 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 10:00:04.0000000 GameState.DebugPrintPower() - SHOW_ENTITY - Updating Entity=500 CardID=BG_ShopBuff",
            "D 10:00:04.0000000 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 10:00:04.0000000 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 10:00:04.0000000 GameState.DebugPrintPower() -     tag=ZONE value=SETASIDE",
            "D 10:00:04.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=500 tag=ZONE value=PLAY",
            "D 10:00:04.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=500 tag=TAG_SCRIPT_DATA_NUM_1 value=4",
            "D 10:00:04.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=500 tag=TAG_SCRIPT_DATA_NUM_2 value=4",
            "D 10:00:04.1000000 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=501 CardID=BG_ShopBuff_Elemental",
            "D 10:00:04.1000000 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 10:00:04.1000000 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 10:00:04.1000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=501 tag=TAG_SCRIPT_DATA_NUM_1 value=2",
            "D 10:00:04.1000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=501 tag=TAG_SCRIPT_DATA_NUM_2 value=2",
            "D 10:00:04.2000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TAVERN_SPELL_ATTACK_INCREASE value=1",
            "D 10:00:04.2000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TAVERN_SPELL_HEALTH_INCREASE value=3",
            # Opponent's BG_ShopBuff (controller=9) should be ignored
            "D 10:00:04.3000000 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=502 CardID=BG_ShopBuff",
            "D 10:00:04.3000000 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 10:00:04.3000000 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 10:00:04.3000000 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=50",
            "D 10:00:04.3000000 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=50",
            # Reroll -> Roll 2 (carries over +4/+4, Elemental +2/+2, Spell +1/+3)
            "D 10:00:05.0000000 GameState.DebugPrintPower() - BLOCK_START BlockType=PLAY Entity=[entityName=Refresh id=50 zone=PLAY zonePos=0 cardId=TB_BaconShop_8p_Reroll_Button player=1]",
            "D 10:00:05.0000000 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=ZONE value=REMOVEDFROMGAME",
            "D 10:00:05.0000000 GameState.DebugPrintPower() -     FULL_ENTITY - Creating ID=102 CardID=BG20_100",
            "D 10:00:05.0000000 GameState.DebugPrintPower() -         tag=CONTROLLER value=9",
            "D 10:00:05.0000000 GameState.DebugPrintPower() -         tag=ZONE value=PLAY",
            "D 10:00:05.0000000 GameState.DebugPrintPower() -         tag=CARDTYPE value=MINION",
            "D 10:00:05.0000000 GameState.DebugPrintPower() - BLOCK_END",
            "D 10:00:06.0000000 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE",
        ]
        log_path = os.path.join(self.tmp_dir.name, "tavern_buff.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        return log_path

    def test_tavern_buff_parsed_per_roll_and_rendered_in_html(self):
        log_path = self._build_log()
        games = bg_review.parse_power_log(log_path)
        self.assertEqual(len(games), 1)
        rolls = games[0]["turns"][1]["rolls"]
        self.assertEqual(len(rolls), 3)

        # Roll 0: no buffs
        self.assertEqual(rolls[0]["tavern_buff_start"], {"all": (0, 0), "tribes": {}, "spell": (0, 0)})
        self.assertEqual(rolls[0]["tavern_buff_end"], {"all": (0, 0), "tribes": {}, "spell": (0, 0)})

        # Roll 1: increased mid-roll; opponent's +50/+50 BG_ShopBuff ignored
        self.assertEqual(rolls[1]["tavern_buff_start"], {"all": (0, 0), "tribes": {}, "spell": (0, 0)})
        self.assertEqual(
            rolls[1]["tavern_buff_end"],
            {"all": (4, 4), "tribes": {"ELEMENTAL": (2, 2)}, "spell": (1, 3)},
        )

        # Roll 2: starts and ends with carried-over buff values
        self.assertEqual(
            rolls[2]["tavern_buff_start"],
            {"all": (4, 4), "tribes": {"ELEMENTAL": (2, 2)}, "spell": (1, 3)},
        )
        self.assertEqual(rolls[2]["tavern_buff_end"], rolls[2]["tavern_buff_start"])

        # HTML (JA & EN)
        ja_html = os.path.join(self.tmp_dir.name, "buff_ja.html")
        en_html = os.path.join(self.tmp_dir.name, "buff_en.html")
        bg_review.generate_html(games, ja_html, card_catalog=self.ja_catalog, lang="ja", offline=True)
        bg_review.generate_html(games, en_html, card_catalog=self.en_catalog, lang="en", offline=True)

        with open(ja_html, encoding="utf-8") as f:
            ja_doc = f.read()
        self.assertIn("酒場バフ</span><span class='tavern-buff-val'>+0/+0</span><span class='gold-arrow'>→</span><span class='tavern-buff-val'>+4/+4</span>", ja_doc)
        self.assertIn("酒場バフ</span><span class='tavern-buff-val'>+4/+4</span>", ja_doc)
        self.assertIn("酒場バフ(エレメンタル)</span><span class='tavern-buff-val'>+2/+2</span>", ja_doc)
        self.assertIn("酒場呪文バフ</span><span class='tavern-buff-val'>+1/+3</span>", ja_doc)
        self.assertNotIn("+50/+50", ja_doc)
        # Roll 0 has no buff, so only Roll 1 & Roll 2 render roll-buff-bar
        self.assertEqual(ja_doc.count("<span class='roll-buff-bar'>"), 2)

        with open(en_html, encoding="utf-8") as f:
            en_doc = f.read()
        self.assertIn("Tavern Buff</span><span class='tavern-buff-val'>+4/+4</span>", en_doc)
        self.assertIn("Tavern (Elemental)</span><span class='tavern-buff-val'>+2/+2</span>", en_doc)
        self.assertIn("Tavern Spell</span><span class='tavern-buff-val'>+1/+3</span>", en_doc)

        # AI text remains unaffected
        ai_path = os.path.join(self.tmp_dir.name, "buff_ai.md")
        bg_review.generate_ai_text(games, ai_path, card_catalog=self.ja_catalog, lang="ja")
        with open(ai_path, encoding="utf-8") as f:
            ai_doc = f.read()
        self.assertNotIn("酒場バフ", ai_doc)
        self.assertNotIn("酒場呪文バフ", ai_doc)


FAKE_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
FAKE_JPG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32


class TestImageCache(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.cache_dir = os.path.join(self.tmp_dir.name, "cache")
        self.log_path = os.path.join(self.tmp_dir.name, "Power.log")
        with open(self.log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_synthetic_power_log())
        self.catalog_ja = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_JA, lang="ja")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_sync_image_cache_download_fallback_and_reuse(self):
        calls = []

        def fake_urlopen(req, timeout=10):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            calls.append(url)
            if url.endswith("/bgs/latest/jaJP/256x/BG_Minion_01.png"):
                return _FakeHTTPResponse(FAKE_PNG_BYTES)
            if url.endswith("/bgs/latest/jaJP/256x/BG_Minion_01_G.png"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            if url.endswith("/render/latest/jaJP/256x/BG_Minion_01_G.png"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            if url.endswith("/render/latest/jaJP/256x/BG37_HERO_300.png"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            if url.endswith("/bgs/latest/jaJP/256x/BG37_HERO_300.png"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            if url.endswith("/v1/256x/BG37_HERO_300.jpg"):
                return _FakeHTTPResponse(FAKE_JPG_BYTES)
            if url.endswith("/v1/256x/BG_Minion_01.jpg"):
                return _FakeHTTPResponse(FAKE_JPG_BYTES)
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        card_reqs = [
            ("BG_Minion_01", False),
            ("BG_Minion_01_G", False),
            ("BG37_HERO_300", True),
        ]
        art_cids = ["BG_Minion_01", "BG37_HERO_300"]

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            card_uris, art_uris = bg_review.sync_card_image_cache(
                card_reqs,
                art_card_ids=art_cids,
                lang="ja",
                cache_dir=self.cache_dir,
            )

        self.assertTrue(card_uris[("BG_Minion_01", False)].startswith("file:///"))
        self.assertTrue(card_uris[("BG_Minion_01", False)].endswith("/BG_Minion_01.png"))
        # _G 404 falls back to non-golden bgs PNG
        self.assertEqual(card_uris[("BG_Minion_01_G", False)], card_uris[("BG_Minion_01", False)])
        # Hero render+bgs 404 falls back to art JPG
        self.assertTrue(card_uris[("BG37_HERO_300", True)].endswith("/BG37_HERO_300.jpg"))
        self.assertTrue(art_uris["BG_Minion_01"].endswith("/BG_Minion_01.jpg"))
        self.assertTrue(art_uris["BG37_HERO_300"].endswith("/BG37_HERO_300.jpg"))
        first_call_count = len(calls)
        self.assertGreater(first_call_count, 0)

        # Second run reuses both cached files and 404 negative cache -> 0 network calls
        calls.clear()
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            card_uris2, art_uris2 = bg_review.sync_card_image_cache(
                card_reqs,
                art_card_ids=art_cids,
                lang="ja",
                cache_dir=self.cache_dir,
            )
        self.assertEqual(calls, [])
        self.assertEqual(card_uris2, card_uris)
        self.assertEqual(art_uris2, art_uris)

        # Offline mode uses cached images with zero network calls
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("offline must not fetch")):
            card_uris_off, art_uris_off = bg_review.sync_card_image_cache(
                card_reqs + [("BG_Uncached_999", False)],
                art_card_ids=art_cids + ["BG_Uncached_999"],
                lang="ja",
                cache_dir=self.cache_dir,
                offline=True,
            )
        self.assertEqual(card_uris_off[("BG_Minion_01", False)], card_uris[("BG_Minion_01", False)])
        self.assertNotIn(("BG_Uncached_999", False), card_uris_off)
        self.assertNotIn("BG_Uncached_999", art_uris_off)

        # refresh_cache=True re-fetches even cached & previously-404 entries
        calls.clear()
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            bg_review.sync_card_image_cache(
                [("BG37_HERO_300", True)],
                lang="ja",
                cache_dir=self.cache_dir,
                refresh_cache=True,
            )
        self.assertTrue(any(u.endswith("/render/latest/jaJP/256x/BG37_HERO_300.png") for u in calls))
        self.assertTrue(any(u.endswith("/v1/256x/BG37_HERO_300.jpg") for u in calls))

    def test_sync_image_cache_rejects_invalid_image_payload(self):
        def fake_html_200(req, timeout=10):
            return _FakeHTTPResponse(b"<html><body>Error page</body></html>")

        with mock.patch("urllib.request.urlopen", side_effect=fake_html_200):
            card_uris, _ = bg_review.sync_card_image_cache(
                [("BG_Minion_01", False)],
                lang="ja",
                cache_dir=self.cache_dir,
            )
        self.assertEqual(card_uris, {})

    def test_generate_html_local_cache_and_online_images_mode(self):
        games = bg_review.parse_power_log(self.log_path)
        local_html = os.path.join(self.tmp_dir.name, "local.html")
        online_html = os.path.join(self.tmp_dir.name, "online.html")

        def fake_urlopen(req, timeout=10):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if url.endswith(".jpg"):
                return _FakeHTTPResponse(FAKE_JPG_BYTES)
            return _FakeHTTPResponse(FAKE_PNG_BYTES)

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            bg_review.generate_html(
                games,
                local_html,
                card_catalog=self.catalog_ja,
                lang="ja",
                use_local_images=True,
                image_cache_dir=self.cache_dir,
            )

        with open(local_html, encoding="utf-8") as f:
            local_doc = f.read()
        self.assertIn("src='img_cache/", local_doc)
        self.assertIn("img_cache/bgs/jaJP/256x/BG_Minion_01.png", local_doc)
        self.assertTrue(
            os.path.isfile(os.path.join(self.tmp_dir.name, "img_cache", "bgs", "jaJP", "256x", "BG_Minion_01.png"))
        )
        # Never leak OS username or absolute file:/// paths into generated HTML
        self.assertNotIn("file:///", local_doc)
        home_norm = os.path.expanduser("~").replace("\\", "/")
        self.assertNotIn(home_norm, local_doc)
        self.assertNotIn("\x00BG_IMG_SRC", local_doc)
        self.assertNotIn("\x00BG_LOCAL_ART_MAP", local_doc)
        # Fallback JS still includes primary online URLs when local relative file is unavailable (e.g. Web hosting)
        self.assertIn("`${RENDER_BASE}/${cid}.png`, `${BGS_BASE}/${cid}.png`", local_doc)
        self.assertIn("`${BGS_BASE}/${cid}.png`,", local_doc)

        # --online-images / use_local_images=False must never write img_cache/ or file:/// paths or download
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("online-images must not download")):
            bg_review.generate_html(
                games,
                online_html,
                card_catalog=self.catalog_ja,
                lang="ja",
                use_local_images=False,
                image_cache_dir=self.cache_dir,
            )
        with open(online_html, encoding="utf-8") as f:
            online_doc = f.read()
        self.assertNotIn("file:///", online_doc)
        self.assertNotIn("img_cache/", online_doc)
        self.assertIn("https://art.hearthstonejson.com/v1/bgs/latest/jaJP/256x/BG_Minion_01.png", online_doc)
        self.assertIn("const LOCAL_ART_MAP = {};", online_doc)

    def test_cli_online_images_flag_passed_to_watch_and_oneshot(self):
        with mock.patch.object(bg_review, "watch_power_log") as m_watch:
            bg_review.main(["--watch", "--online-images", "--offline"])
            self.assertTrue(m_watch.call_args.kwargs["online_images"])

        out_html = os.path.join(self.tmp_dir.name, "cli_online.html")
        with mock.patch.object(bg_review, "fetch_card_catalog", return_value=self.catalog_ja):
            bg_review.main(["--log", self.log_path, "--online-images", "--offline", "-o", out_html])
        with open(out_html, encoding="utf-8") as f:
            doc = f.read()
        self.assertNotIn("file:///", doc)
        self.assertIn("https://art.hearthstonejson.com/v1/bgs/latest/jaJP/256x/BG_Minion_01.png", doc)

    def test_combat_replay_local_art_map_populated(self):
        # _collect_replay_art_cids collects myHero/oppHero and all step board keys (my/opp/myBefore/oppBefore/myAfter/oppAfter)
        replay_map = {
            "1-1": {
                "myHero": {"cid": "TB_BaconShop_HERO_43", "name": "ブラン", "hp": 30, "armor": 0},
                "oppHero": {"cid": "BG28_HERO_801", "name": "ホリ＝デイ", "hp": 30, "armor": 0},
                "steps": [
                    {
                        "kind": "start",
                        "my": [{"id": "1", "cid": "BG_Minion_01"}],
                        "opp": [{"id": "2", "cid": "BG_Minion_02"}],
                    },
                    {
                        "kind": "attack",
                        "myBefore": [{"id": "1", "cid": "BG_Minion_01"}],
                        "oppBefore": [{"id": "2", "cid": "BG_Minion_02"}],
                        "myAfter": [{"id": "1", "cid": "BG_Minion_01"}],
                        "oppAfter": [{"id": "3", "cid": "BG_Minion_03"}],
                    },
                ],
            }
        }
        collected = bg_review._collect_replay_art_cids(replay_map)
        self.assertEqual(
            collected,
            {"TB_BaconShop_HERO_43", "BG28_HERO_801", "BG_Minion_01", "BG_Minion_02", "BG_Minion_03"},
        )

        # End-to-end HTML generation populates LOCAL_ART_MAP with file:/// URIs for combat replay
        replay_test = TestCombatReplay()
        replay_log_path = os.path.join(self.tmp_dir.name, "replay_art.log")
        with open(replay_log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(replay_test._build_combat_replay_log())
        games = bg_review.parse_power_log(replay_log_path)
        out_html = os.path.join(self.tmp_dir.name, "replay_art.html")

        def fake_urlopen(req, timeout=10):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if url.endswith(".jpg"):
                return _FakeHTTPResponse(FAKE_JPG_BYTES)
            return _FakeHTTPResponse(FAKE_PNG_BYTES)

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            bg_review.generate_html(
                games,
                out_html,
                card_catalog=self.catalog_ja,
                lang="ja",
                use_local_images=True,
                image_cache_dir=self.cache_dir,
            )

        with open(out_html, encoding="utf-8") as f:
            doc = f.read()
        self.assertNotIn("file:///", doc)
        m = bg_review.re.search(r"const LOCAL_ART_MAP = (\{.*?\});", doc)
        self.assertIsNotNone(m)
        art_map = json.loads(m.group(1))
        for cid in ("TB_BaconShop_HERO_43", "BG28_HERO_801", "BG_Minion_01", "BG_Minion_03"):
            self.assertIn(cid, art_map)
            self.assertEqual(art_map[cid], f"img_cache/art/256x/{cid}.jpg")
            self.assertTrue(
                os.path.isfile(os.path.join(self.tmp_dir.name, "img_cache", "art", "256x", f"{cid}.jpg"))
            )

    def test_stage_output_image_refreshes_updated_cache_and_copies_on_link_error(self):
        out_img_dir = os.path.join(self.tmp_dir.name, "out", "img_cache")
        v1_bytes = b"\x89PNG\r\n\x1a\n" + b"A" * 32
        v2_bytes = b"\x89PNG\r\n\x1a\n" + b"B" * 48

        with mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(v1_bytes)):
            refs1, _ = bg_review.sync_card_image_cache(
                [("BG_Minion_01", False)],
                lang="ja",
                cache_dir=self.cache_dir,
                output_image_dir=out_img_dir,
            )
        self.assertEqual(refs1[("BG_Minion_01", False)], "img_cache/bgs/jaJP/256x/BG_Minion_01.png")
        staged_file = os.path.join(out_img_dir, "bgs", "jaJP", "256x", "BG_Minion_01.png")
        with open(staged_file, "rb") as f:
            self.assertEqual(f.read(), v1_bytes)

        # Refresh updates both shared cache and staged output image (even when os.link fails across drives)
        with mock.patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(v2_bytes)), \
             mock.patch("os.link", side_effect=OSError("cross-device link")):
            bg_review.sync_card_image_cache(
                [("BG_Minion_01", False)],
                lang="ja",
                cache_dir=self.cache_dir,
                refresh_cache=True,
                output_image_dir=out_img_dir,
            )
        with open(staged_file, "rb") as f:
            self.assertEqual(f.read(), v2_bytes)


class TestResilientKeyword(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.ja_catalog = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_JA, lang="ja")
        self.en_catalog = bg_review._build_catalog_from_cards(SAMPLE_RAW_CARDS_EN, lang="en")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_resilient_parsed_and_rendered_in_html_replay_and_ai_md(self):
        lines = [
            "D 12:00:00.000 GameState.DebugPrintPower() - CREATE_GAME",
            "D 12:00:00.001 GameState.DebugPrintPower() -     Player EntityID=2 PlayerID=1 GameAccountId=[hi=1 lo=12345]",
            "D 12:00:00.002 GameState.DebugPrintPower() -     Player EntityID=3 PlayerID=2 GameAccountId=[hi=0 lo=0]",
            "D 12:00:00.003 GameState.DebugPrintGame() - PlayerID=1, PlayerName=TestPlayer#1234",
            "D 12:00:00.004 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
            "D 12:00:00.005 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_43",
            "D 12:00:00.006 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:00.007 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.008 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:00.009 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:00.010 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=HERO_ENTITY value=10",
            "D 12:00:00.011 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=20 CardID=TB_BaconShopBob",
            "D 12:00:00.012 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:00.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:00.014 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            # Turn 1 Recruit
            "D 12:00:01.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=1",
            "D 12:00:01.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TURN value=1",
            # Own minion with TAUNT + KEYWORD_RESILIENT
            "D 12:00:01.100 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=101 CardID=BG_Minion_01",
            "D 12:00:01.101 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.102 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:01.103 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.104 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:01.105 GameState.DebugPrintPower() -     tag=ATK value=3",
            "D 12:00:01.106 GameState.DebugPrintPower() -     tag=HEALTH value=5",
            "D 12:00:01.107 GameState.DebugPrintPower() -     tag=TAUNT value=1",
            "D 12:00:01.108 GameState.DebugPrintPower() -     tag=KEYWORD_RESILIENT value=1",
            "D 12:00:01.109 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
            # Combat starts
            "D 12:00:02.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=0",
            "D 12:00:02.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=2",
            "D 12:00:02.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=20 tag=ZONE value=SETASIDE",
            "D 12:00:02.003 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=30 CardID=BG28_HERO_801",
            "D 12:00:02.004 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.005 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:02.006 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.007 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            "D 12:00:02.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=201 CardID=BG_Minion_03",
            "D 12:00:02.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=2",
            "D 12:00:02.012 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.013 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.014 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:02.015 GameState.DebugPrintPower() -     tag=ATK value=4",
            "D 12:00:02.016 GameState.DebugPrintPower() -     tag=HEALTH value=4",
            "D 12:00:02.017 GameState.DebugPrintPower() -     tag=KEYWORD_RESILIENT value=1",
            "D 12:00:02.018 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_START",
            # Attack removes KEYWORD_RESILIENT from opp 201 mid-combat (e.g. Sin'dorei Straight Shot)
            "D 12:00:02.100 GameState.DebugPrintPower() - BLOCK_START BlockType=ATTACK Entity=101",
            "D 12:00:02.101 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_ATTACKER value=101",
            "D 12:00:02.102 GameState.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=PROPOSED_DEFENDER value=201",
            "D 12:00:02.103 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=ATTACKING value=1",
            "D 12:00:02.104 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DEFENDING value=1",
            "D 12:00:02.105 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=KEYWORD_RESILIENT value=0",
            "D 12:00:02.106 GameState.DebugPrintPower() -     META_DATA - Meta=DAMAGE Data=3 InfoCount=1",
            "D 12:00:02.107 GameState.DebugPrintPower() -         Info[0] = 201",
            "D 12:00:02.108 GameState.DebugPrintPower() -     TAG_CHANGE Entity=201 tag=DAMAGE value=3",
            "D 12:00:02.109 GameState.DebugPrintPower() -     META_DATA - Meta=DAMAGE Data=2 InfoCount=1",
            "D 12:00:02.110 GameState.DebugPrintPower() -         Info[0] = 101",
            "D 12:00:02.111 GameState.DebugPrintPower() -     TAG_CHANGE Entity=101 tag=DAMAGE value=2",
            "D 12:00:02.112 GameState.DebugPrintPower() - BLOCK_END",
            "D 12:00:02.400 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=BOARD_VISUAL_STATE value=1",
            "D 12:00:02.500 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=PLAYSTATE value=WON",
            "D 12:00:02.501 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE",
        ]
        log_path = os.path.join(self.tmp_dir.name, "resilient.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")

        games = bg_review.parse_power_log(log_path)
        self.assertEqual(len(games), 1)
        t1 = games[0]["turns"][1]
        self.assertTrue(t1["board_end"][0]["resilient"])
        self.assertTrue(t1["combat"]["opp_board"][0]["resilient"])

        # Replay steps track rs=1 before attack and rs=0 after removal
        steps = t1["combat"]["replay"]["steps"]
        atk_step = [s for s in steps if s["kind"] == "attack"][0]
        self.assertEqual(atk_step["myBefore"][0]["rs"], 1)
        self.assertEqual(atk_step["oppBefore"][0]["rs"], 1)
        self.assertEqual(atk_step["oppAfter"][0]["rs"], 0)

        # HTML (JA & EN)
        ja_html = os.path.join(self.tmp_dir.name, "resilient_ja.html")
        en_html = os.path.join(self.tmp_dir.name, "resilient_en.html")
        bg_review.generate_html(games, ja_html, card_catalog=self.ja_catalog, lang="ja", offline=True)
        bg_review.generate_html(games, en_html, card_catalog=self.en_catalog, lang="en", offline=True)
        with open(ja_html, encoding="utf-8") as f:
            ja_doc = f.read()
        with open(en_html, encoding="utf-8") as f:
            en_doc = f.read()
        self.assertIn("<span class='kw-tag kw-resilient'>強靭</span>", ja_doc)
        self.assertIn('"kw_resilient":"強靭"', ja_doc)
        self.assertIn('"rs":1', ja_doc)
        self.assertIn("<span class='kw-tag kw-resilient'>Resilient</span>", en_doc)
        self.assertIn('"kw_resilient":"Resilient"', en_doc)

        # AI Markdown (JA & EN)
        ja_ai = os.path.join(self.tmp_dir.name, "resilient_ja_ai.md")
        en_ai = os.path.join(self.tmp_dir.name, "resilient_en_ai.md")
        bg_review.generate_ai_text(games, ja_ai, card_catalog=self.ja_catalog, lang="ja")
        bg_review.generate_ai_text(games, en_ai, card_catalog=self.en_catalog, lang="en")
        with open(ja_ai, encoding="utf-8") as f:
            ja_md = f.read()
        with open(en_ai, encoding="utf-8") as f:
            en_md = f.read()
        self.assertIn("[挑発/強靭]", ja_md)
        self.assertIn("[強靭]", ja_md)
        self.assertIn("[Taunt/Resilient]", en_md)
        self.assertIn("[Resilient]", en_md)


class TestMinionBuffTooltip(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        cards_ja = [
            {"id": "TB_BaconShop_HERO_49", "dbfId": 1, "name": "マイエヴ", "type": "HERO"},
            {"id": "TB_BaconShop_HERO_01", "dbfId": 2, "name": "エドウィン", "type": "HERO"},
            {"id": "BG28_707", "dbfId": 100, "name": "動くアゼライト", "type": "MINION", "techLevel": 4, "attack": 6, "health": 6},
            {"id": "BG20_100", "dbfId": 101, "name": "レイザーフェンの地術師", "type": "MINION", "techLevel": 1, "attack": 3, "health": 1},
            {"id": "BG35_911", "dbfId": 200, "name": "魔力吸収", "type": "BATTLEGROUND_SPELL"},
            {"id": "BG35_911e", "dbfId": 201, "name": "強すぎる魔力欲", "type": "ENCHANTMENT", "text": "+0/+0"},
            {"id": "BG37_891_W", "dbfId": 202, "name": "水の加護", "type": "BATTLEGROUND_SPELL"},
            {"id": "BG37_891e2", "dbfId": 203, "name": "加護を請うた精霊", "type": "ENCHANTMENT", "text": "+0/+0"},
            {"id": "BG20_GEMe", "dbfId": 204, "name": "Blood Gem", "type": "ENCHANTMENT", "text": "Increased stats"},
            {"id": "BG20_GEMe2", "dbfId": 205, "name": "血の宝石", "type": "ENCHANTMENT", "text": "+1/+1"},
            {"id": "BG_DEEP_015", "dbfId": 206, "name": "義手", "type": "MINION", "attack": 3, "health": 1},
            {"id": "BG_DEEP_015e", "dbfId": 207, "name": "義手", "type": "ENCHANTMENT", "text": "蘇り"},
            {"id": "BG36_356e", "dbfId": 208, "name": "正義の大天使", "type": "ENCHANTMENT", "text": "攻撃力・体力が0/0になった。"},
        ]
        cards_en = [
            {"id": "TB_BaconShop_HERO_49", "dbfId": 1, "name": "Maiev", "type": "HERO"},
            {"id": "TB_BaconShop_HERO_01", "dbfId": 2, "name": "Edwin", "type": "HERO"},
            {"id": "BG28_707", "dbfId": 100, "name": "Living Azerite", "type": "MINION", "techLevel": 4, "attack": 6, "health": 6},
            {"id": "BG20_100", "dbfId": 101, "name": "Razorfen Geomancer", "type": "MINION", "techLevel": 1, "attack": 3, "health": 1},
            {"id": "BG35_911", "dbfId": 200, "name": "Siphon Magic", "type": "BATTLEGROUND_SPELL"},
            {"id": "BG35_911e", "dbfId": 201, "name": "Arcane Greed", "type": "ENCHANTMENT", "text": "+0/+0."},
            {"id": "BG37_891_W", "dbfId": 202, "name": "Water Blessing", "type": "BATTLEGROUND_SPELL"},
            {"id": "BG37_891e2", "dbfId": 203, "name": "Invoked Spirit", "type": "ENCHANTMENT", "text": "+0/+0."},
            {"id": "BG20_GEMe", "dbfId": 204, "name": "Blood Gem", "type": "ENCHANTMENT", "text": "Increased stats"},
            {"id": "BG20_GEMe2", "dbfId": 205, "name": "Blood Gems", "type": "ENCHANTMENT", "text": "+1/+1."},
            {"id": "BG_DEEP_015", "dbfId": 206, "name": "Prosthetic Hand", "type": "MINION", "attack": 3, "health": 1},
            {"id": "BG_DEEP_015e", "dbfId": 207, "name": "Prosthetic Hand", "type": "ENCHANTMENT", "text": "Reborn"},
            {"id": "BG36_356e", "dbfId": 208, "name": "Archangel of Justice", "type": "ENCHANTMENT", "text": "Stats set to 0/0."},
        ]
        self.ja_catalog = bg_review._build_catalog_from_cards(cards_ja, lang="ja")
        self.en_catalog = bg_review._build_catalog_from_cards(cards_en, lang="en")

    def test_opponent_minion_enchantments_parsed_and_rendered_in_tooltip(self):
        lines = [
            "D 12:00:00.000 GameState.DebugPrintPower() - CREATE_GAME",
            "D 12:00:00.001 GameState.DebugPrintPower() -     Player EntityID=2 PlayerID=1 GameAccountId=[hi=144 lo=111]",
            "D 12:00:00.002 GameState.DebugPrintPower() -     Player EntityID=3 PlayerID=9 GameAccountId=[hi=0 lo=0]",
            "D 12:00:00.003 GameState.DebugPrintGame() - GameType=GT_BATTLEGROUNDS",
            "D 12:00:00.004 GameState.DebugPrintGame() - PlayerID=1, PlayerName=TestPlayer#1234",
            "D 12:00:00.010 GameState.DebugPrintPower() -     FULL_ENTITY - Creating ID=10 CardID=TB_BaconShop_HERO_49",
            "D 12:00:00.011 GameState.DebugPrintPower() -         tag=CONTROLLER value=1",
            "D 12:00:00.012 GameState.DebugPrintPower() -         tag=ZONE value=PLAY",
            "D 12:00:00.013 GameState.DebugPrintPower() -         tag=CARDTYPE value=HERO",
            "D 12:00:00.014 GameState.DebugPrintPower() -         tag=HEALTH value=30",
            "D 12:00:00.015 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=HERO_ENTITY value=10",
            # Recruit Turn 1
            "D 12:00:01.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=1",
            "D 12:00:01.001 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=TURN value=1",
            "D 12:00:01.002 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=RESOURCES value=3",
            "D 12:00:01.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=101 CardID=BG20_100",
            "D 12:00:01.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=1",
            "D 12:00:01.012 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:01.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:01.014 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:01.015 GameState.DebugPrintPower() -     tag=ATK value=3",
            "D 12:00:01.016 GameState.DebugPrintPower() -     tag=HEALTH value=1",
            # Combat Turn 1
            "D 12:00:02.000 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=CURRENT_PLAYER value=0",
            "D 12:00:02.005 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=200 CardID=TB_BaconShop_HERO_01",
            "D 12:00:02.006 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.007 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.008 GameState.DebugPrintPower() -     tag=CARDTYPE value=HERO",
            "D 12:00:02.009 GameState.DebugPrintPower() -     tag=HEALTH value=30",
            # Opponent buffed minion (6/6 -> 139/135)
            "D 12:00:02.010 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=201 CardID=BG28_707",
            "D 12:00:02.011 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.012 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.013 GameState.DebugPrintPower() -     tag=CARDTYPE value=MINION",
            "D 12:00:02.014 GameState.DebugPrintPower() -     tag=ZONE_POSITION value=1",
            "D 12:00:02.015 GameState.DebugPrintPower() -     tag=ATK value=139",
            "D 12:00:02.016 GameState.DebugPrintPower() -     tag=HEALTH value=135",
            # Ench 1: Arcane Greed +108/+106 (creator: Siphon Magic)
            "D 12:00:02.020 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=301 CardID=BG35_911e",
            "D 12:00:02.021 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.022 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.023 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.024 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.025 GameState.DebugPrintPower() -     tag=CREATOR_DBID value=200",
            "D 12:00:02.026 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=108",
            "D 12:00:02.027 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=106",
            # Ench 2 & 3: Duplicate Invoked Spirit +6/+6 x2 (should aggregate to +12/+12 x2)
            "D 12:00:02.030 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=302 CardID=BG37_891e2",
            "D 12:00:02.031 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.032 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.033 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.034 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.035 GameState.DebugPrintPower() -     tag=CREATOR_DBID value=202",
            "D 12:00:02.036 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=6",
            "D 12:00:02.037 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=6",
            "D 12:00:02.040 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=303 CardID=BG37_891e2",
            "D 12:00:02.041 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.042 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.043 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.044 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.045 GameState.DebugPrintPower() -     tag=CREATOR_DBID value=202",
            "D 12:00:02.046 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=6",
            "D 12:00:02.047 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=6",
            # Ench 4: Invisible Blood Gem (must be excluded) + Ench 5: Visible Blood Gem +10/+10
            "D 12:00:02.050 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=304 CardID=BG20_GEMe",
            "D 12:00:02.051 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.052 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.053 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.054 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.055 GameState.DebugPrintPower() -     tag=ENCHANTMENT_INVISIBLE value=1",
            "D 12:00:02.056 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=10",
            "D 12:00:02.057 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=10",
            "D 12:00:02.060 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=305 CardID=BG20_GEMe2",
            "D 12:00:02.061 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.062 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.063 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.064 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.065 GameState.DebugPrintPower() -     tag=CREATOR_DBID value=204",
            "D 12:00:02.066 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=10",
            "D 12:00:02.067 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=10",
            # Ench 6: Magnetic Prosthetic Hand (+3/+1, Reborn)
            "D 12:00:02.070 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=306 CardID=BG_DEEP_015e",
            "D 12:00:02.071 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.072 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.073 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.074 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.075 GameState.DebugPrintPower() -     tag=MAGNETIC value=1",
            "D 12:00:02.076 GameState.DebugPrintPower() -     tag=CREATOR_DBID value=206",
            "D 12:00:02.077 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=3",
            "D 12:00:02.078 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=1",
            # Ench 7: Stat-set effect (0/0 -> 50/50)
            "D 12:00:02.080 GameState.DebugPrintPower() - FULL_ENTITY - Creating ID=307 CardID=BG36_356e",
            "D 12:00:02.081 GameState.DebugPrintPower() -     tag=CONTROLLER value=9",
            "D 12:00:02.082 GameState.DebugPrintPower() -     tag=CARDTYPE value=ENCHANTMENT",
            "D 12:00:02.083 GameState.DebugPrintPower() -     tag=ATTACHED value=201",
            "D 12:00:02.084 GameState.DebugPrintPower() -     tag=ZONE value=PLAY",
            "D 12:00:02.085 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_1 value=50",
            "D 12:00:02.086 GameState.DebugPrintPower() -     tag=TAG_SCRIPT_DATA_NUM_2 value=50",
            "D 12:00:02.100 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_ACTION",
            "D 12:00:02.200 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STEP value=MAIN_END",
            "D 12:00:02.500 GameState.DebugPrintPower() - TAG_CHANGE Entity=TestPlayer#1234 tag=PLAYSTATE value=WON",
            "D 12:00:02.501 GameState.DebugPrintPower() - TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE",
        ]
        log_path = os.path.join(self.tmp_dir.name, "opp_buffs.log")
        with open(log_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")

        games = bg_review.parse_power_log(log_path)
        self.assertEqual(len(games), 1)
        opp_m = games[0]["turns"][1]["combat"]["opp_board"][0]
        # Invisible BG20_GEMe must be excluded -> 6 visible enchantments
        self.assertEqual(len(opp_m["enchantments"]), 6)
        self.assertNotIn("BG20_GEMe", [e["card_id"] for e in opp_m["enchantments"]])
        # Unbuffed own minion has empty enchantments
        my_m = games[0]["turns"][1]["board_end"][0]
        self.assertEqual(my_m["enchantments"], [])

        ja_html = os.path.join(self.tmp_dir.name, "opp_buffs_ja.html")
        en_html = os.path.join(self.tmp_dir.name, "opp_buffs_en.html")
        bg_review.generate_html(games, ja_html, card_catalog=self.ja_catalog, lang="ja", offline=True)
        bg_review.generate_html(games, en_html, card_catalog=self.en_catalog, lang="en", offline=True)

        with open(ja_html, encoding="utf-8") as f:
            ja_doc = f.read()
        with open(en_html, encoding="utf-8") as f:
            en_doc = f.read()

        self.assertIn("id='buff-tooltip'", ja_doc)
        self.assertIn("data-buff-id='0'", ja_doc)
        self.assertIn("stat-pill-buffed", ja_doc)

        m_ja = re.search(r"<script id='minion-buffs' type='application/json'>\n(.*?)\n</script>", ja_doc, re.S)
        self.assertIsNotNone(m_ja)
        ja_data = json.loads(m_ja.group(1))
        self.assertEqual(len(ja_data), 1)
        entry = ja_data["0"]
        self.assertEqual(entry["name"], "動くアゼライト")
        self.assertEqual(entry["baseAtk"], 6)
        self.assertEqual(entry["baseHp"], 6)
        rows = entry["rows"]
        # Sorted by stat size desc: +108/+106 -> +12/+12 (x2) -> +10/+10 -> Magnetic +3/+1 -> Set 50/50
        self.assertEqual(rows[0], {"k": "stat", "n": "強すぎる魔力欲", "v": "+108/+106", "s": "魔力吸収"})
        self.assertEqual(rows[1], {"k": "stat", "n": "加護を請うた精霊", "v": "+12/+12", "s": "水の加護", "c": 2})
        self.assertEqual(rows[2], {"k": "stat", "n": "血の宝石", "v": "+10/+10"})
        self.assertEqual(rows[3], {"k": "magnetic", "n": "義手", "t": "蘇り", "v": "+3/+1"})
        self.assertEqual(rows[4], {"k": "effect", "n": "正義の大天使", "t": "攻撃力・体力が50/50になった。"})

        m_en = re.search(r"<script id='minion-buffs' type='application/json'>\n(.*?)\n</script>", en_doc, re.S)
        self.assertIsNotNone(m_en)
        en_data = json.loads(m_en.group(1))
        en_rows = en_data["0"]["rows"]
        self.assertEqual(en_rows[0], {"k": "stat", "n": "Arcane Greed", "v": "+108/+106", "s": "Siphon Magic"})
        self.assertEqual(en_rows[1], {"k": "stat", "n": "Invoked Spirit", "v": "+12/+12", "s": "Water Blessing", "c": 2})
        self.assertEqual(en_rows[4], {"k": "effect", "n": "Archangel of Justice", "t": "Stats set to 50/50."})

        # AI text output remains unaffected
        ai_path = os.path.join(self.tmp_dir.name, "opp_buffs_ai.md")
        bg_review.generate_ai_text(games, ai_path, card_catalog=self.ja_catalog, lang="ja")
        with open(ai_path, encoding="utf-8") as f:
            ai_doc = f.read()
        self.assertNotIn("強すぎる魔力欲", ai_doc)
        self.assertNotIn("minion-buffs", ai_doc)


if __name__ == "__main__":
    unittest.main()
