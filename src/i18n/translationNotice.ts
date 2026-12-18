/**
 * Non-Japanese character & race name translation disclaimers.
 * Shown exclusively in HelpModal's 4th tab when locale !== "ja".
 */

import type { NonJaLocaleCode, TranslationNoticeDoc } from "./types";

export const TRANSLATION_NOTICES: Readonly<Record<NonJaLocaleCode, TranslationNoticeDoc>> = {
  en: {
    title: "Notice on Character & Race Names",
    items: [
      "Character names are compiled based on the character list on each language edition's official website.",
      "Mistranslations, typos, or differences from in-game notation may be present.",
      "Future translation updates to this repository are irregular and do not necessarily follow game release schedules.",
      "You can edit character and race names locally within your browser's user data.",
      "Race names are displayed in Japanese, and there are currently no plans to translate them due to the lack of a reliable primary source.",
    ],
  },
  ko: {
    title: "캐릭터명 및 레이스명 표기 안내",
    items: [
      "각 캐릭터명은 해당 언어판 공식 웹사이트의 캐릭터 목록을 기준으로 작성되었습니다.",
      "오역이나 오표기, 인게임 표기와의 차이가 포함되어 있을 수 있습니다.",
      "저장소 측의 향후 번역 업데이트는 게임 업데이트 일정과 무관하게 비정기적으로 이루어집니다.",
      "캐릭터명과 레이스명은 브라우저의 사용자 데이터 범위 내에서 직접 편집할 수 있습니다.",
      "레이스명은 신뢰할 수 있는 1차 공식 자료를 확보하기 어려워 향후에도 번역 예정이 없습니다.",
    ],
  },
  "zh-TW": {
    title: "角色名稱與賽事名稱標示說明",
    items: [
      "各角色名稱係依據對應語言版官方網站的角色一覽表整理而成。",
      "資料中可能包含誤譯、錯字或與遊戲內實際標示不一致之處。",
      "本專案今後的翻譯更新皆為不定期，並不保證與遊戲更新同步。",
      "您可於瀏覽器的使用者資料範圍內自行編輯角色名稱與賽事名稱。",
      "賽事名稱因缺乏可靠的一手官方資料，今後亦無翻譯計畫。",
    ],
  },
  "zh-CN": {
    title: "角色名称与赛事名称标注说明",
    items: [
      "各角色名称均依据对应语言版官方网站的角色一览整理而成。",
      "内容中可能存在误译、错别字或与游戏内实际标注不一致的情况。",
      "本仓库今后的翻译更新均为不定期进行，不随游戏更新节奏同步。",
      "您可以在浏览器的用户数据范围内自行编辑角色名称与赛事名称。",
      "赛事名称由于缺乏可靠的一手官方资料，今后也没有翻译计划。",
    ],
  },
};
