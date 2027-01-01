/* Tasmee3 (سمّع) — Clean Modern Mushaf Reader Client (100% Offline, Arabic RTL) */

(() => {
  "use strict";

  const ARABIC_DIGITS = ["٠", "١", "٢", "٣", "٤", "٥", "٦", "٧", "٨", "٩"];
  function toArabicDigits(num) {
    return String(num).replace(/\d/g, (d) => ARABIC_DIGITS[Number(d)]);
  }

  function ayahMedallionSvg(ayahNumber) {
    const label = toArabicDigits(ayahNumber);
    return `<span class="ayah-medallion" title="الآية ${label}" aria-label="نهاية الآية ${label}"><svg viewBox="0 0 36 36" aria-hidden="true"><polygon points="18,2 22.5,7.2 29.3,6.7 28.8,13.5 34,18 28.8,22.5 29.3,29.3 22.5,28.8 18,34 13.5,28.8 6.7,29.3 7.2,22.5 2,18 7.2,13.5 6.7,6.7 13.5,7.2" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/><circle cx="18" cy="18" r="10.8" fill="none" stroke="currentColor" stroke-width="0.85" opacity="0.55"/></svg><span class="ayah-medallion-num">${label}</span></span>`;
  }

  const ICON_SUN = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>';
  const ICON_MOON = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
  const ICON_EYE = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/><circle cx="12" cy="12" r="3"/></svg>';
  const ICON_EYE_OFF = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
  const ICON_VOL_ON = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>';
  const ICON_VOL_OFF = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>';

  const state = {
    currentView: "home",
    prevView: "home",
    surahs: [],
    currentSurah: 1,
    startAyah: 1,
    endAyah: 7,
    currentJuz: 1,
    currentPage: 1,
    currentEndPage: 1,
    currentWords: [],
    studyRevealedIndices: new Set(),
    studyHintedIndices: new Set(),
    modelReady: false,
    isHiddenMode: true,
    liveMode: true,
    isRecording: false,
    isChecking: false,
    settings: {
      mode: "normal",
      alert_sensitivity: "calm",
      reciter: "alafasy",
      mic_gain: 1.0,
      mic_calibrated: false,
      confidence_threshold: 0.55,
      hide_text_default: true,
      save_recordings: false,
      live_alert_sound: true,
      adhkar_reminders_enabled: false,
      adhkar_morning_reminder_enabled: false,
      adhkar_evening_reminder_enabled: false,
      adhkar_morning_time: "06:00",
      adhkar_evening_time: "17:00",
      adhkar_sleep_reminder_enabled: false,
      adhkar_sleep_time: "22:30",
      adhkar_after_prayer_reminder_enabled: false,
      adhkar_after_prayer_delay_minutes: 15,
      prayer_city: "cairo",
      prayer_method: "egypt",
      quran_wird_mode: "pages",
      quran_daily_goal_pages: 5,
      quran_khatmah_days: 30,
      quran_reminder_enabled: false,
      quran_reminder_time: "18:00",
      quran_followup_enabled: true,
      quran_followup_delay_hours: 3,
      fasting_mon_thu_enabled: false,
      fasting_mon_thu_time: "18:00",
      friday_kahf_enabled: false,
      friday_kahf_time: "09:00",
      friday_salawat_enabled: false,
      friday_salawat_time: "14:00",
      salawat_schedule: "friday",
      salawat_target_count: 100,
    },
    quranWird: null,
    quranReadMode: "wird", // "wird" | "free"
    quranPage: null,
    quranPageLoading: false,
    quranPageRequestSeq: 0,
    quranPageCache: new Map(),
    quranPageInflight: new Map(),
    quranPrefetchedFor: null,
    quranJumpsDirty: true,
    quranBookmarkQueue: Promise.resolve(),
    quranSelectedAyah: null,
    quranFontSize: 1.65,
    quranReminderTimer: null,
    adhkarCategories: [],
    adhkarLoadedDay: "",
    adhkarGridRendered: false,
    adhkarCategoriesPromise: null,
    adhkarDetailCache: new Map(),
    adhkarDetailInflight: new Map(),
    adhkarWird: {
      day_date: "",
      morning_done: false,
      evening_done: false,
      today_both_done: false,
      streak_days: 0,
      best_streak_days: 0,
      completed_categories_today: [],
    },
    adhkarSubView: "categories", // "categories" | "reader" | "complete"
    adhkarActiveCategory: null,
    adhkarActiveProgress: null,
    adhkarAutoAdvanceTimer: null,
    adhkarReminderTimer: null,
    adhkarTouchStartX: null,
    adhkarTouchStartY: null,
    audioCtx: null,
    mediaStream: null,
    sourceNode: null,
    processorNode: null,
    recordedChunks: [],
    inputSampleRate: 48000,
    recordStartTs: 0,
    recordTimerHandle: null,
    modelPollHandle: null,
    lastResultRange: { surah: 1, start: 1, end: 7 },
    listenQueue: [],
    listenIndex: 0,
    liveSessionId: null,
    livePendingChunks: [],
    livePendingSamples: 0,
    liveOverlapTail: null,
    liveSilenceSamples: 0,
    liveChunkPeakRms: 0,
    liveUploadQueue: [],
    liveUploading: false,
    liveLastState: null,
    liveAlertSeenKeys: new Set(),
    alertAudioCtx: null,
    alertBeepNextAt: 0,
    drillActive: false,
    drillItems: [],
    drillIndex: 0,
    drillWordOffset: 0,
    recentHistory: [],
    mistakesData: null,
    quranSaved: { favorites: [], notes: [] },
    quranSavedTab: "favorites",
    bootDone: false,
    pendingNotifAction: null,
    notifActionsWired: false,
    pendingActionFetched: false,
    lastNotifSyncAt: null,
    lastNotifSyncCount: 0,
    lastNotifReminders: [],
    reminderSaveQueue: Promise.resolve(),
    reminderTimeDebounce: {},
    notifResumeTimer: null,
  };

  const $ = (id) => document.getElementById(id);

  const els = {
    // Views
    viewHome: $("view-home"),
    viewReader: $("view-reader"),
    viewAdhkar: $("view-adhkar"),
    viewQuran: $("view-quran"),
    viewLog: $("view-log"),
    viewSalawat: $("view-salawat"),
    btnBackSalawat: $("btn-back-salawat"),
    btnSalawatReset: $("btn-salawat-reset"),
    btnSalawatTap: $("btn-salawat-tap"),
    salawatTapCount: $("salawat-tap-count"),
    salawatProgressText: $("salawat-progress-text"),
    salawatProgressPct: $("salawat-progress-pct"),
    salawatProgressFill: $("salawat-progress-fill"),
    salawatDoneBanner: $("salawat-done-banner"),
    btnOpenSalawatCounter: $("btn-open-salawat-counter"),
    settingSalawatSchedule: $("setting-salawat-schedule"),
    settingSalawatCountPreset: $("setting-salawat-count-preset"),
    salawatCustomCountWrap: $("salawat-custom-count-wrap"),
    settingSalawatCustomCount: $("setting-salawat-custom-count"),
    btnLogTabSessions: $("btn-log-tab-sessions"),
    btnLogTabMistakes: $("btn-log-tab-mistakes"),
    logPanelSessions: $("log-panel-sessions"),
    logPanelMistakes: $("log-panel-mistakes"),
    logMistakesTabBadge: $("log-mistakes-tab-badge"),
    viewSettings: $("view-settings"),
    themeBtns: document.querySelectorAll(".btn-theme-toggle"),
    themeSlots: document.querySelectorAll(".theme-icon-slot"),
    backBtns: document.querySelectorAll(".btn-back-prev"),
    // Model strip
    modelBanner: $("model-banner"),
    btnDownloadModel: $("btn-download-model"),
    modelProgressWrap: $("model-progress-wrap"),
    modelProgressBar: $("model-progress-bar"),
    modelProgressLabel: $("model-progress-label"),
    modelProgressPct: $("model-progress-pct"),
    modelErrorMsg: $("model-error-msg"),
    // Home
    btnHomeQuran: $("btn-home-quran"),
    btnHomeAdhkar: $("btn-home-adhkar"),
    btnHomeLog: $("btn-home-log"),
    homeMistakesBadge: $("home-mistakes-badge"),
    btnHomeSettings: $("btn-home-settings"),
    homeSurahSearch: $("home-surah-search"),
    homeSurahDropdown: $("home-surah-dropdown"),
    quickChips: document.querySelectorAll(".quick-chip"),
    homeContinueTitle: $("home-continue-title"),
    homeContinueMeta: $("home-continue-meta"),
    btnHomeContinue: $("btn-home-continue"),
    homeWirdCard: $("home-wird-card"),
    homeWirdTitle: $("home-wird-title"),
    homeWirdStreakText: $("home-wird-streak-text"),
    btnWirdMorning: $("btn-wird-morning"),
    wirdMorningBadge: $("wird-morning-badge"),
    btnWirdEvening: $("btn-wird-evening"),
    wirdEveningBadge: $("wird-evening-badge"),
    btnHomeAllAdhkar: $("btn-home-all-adhkar"),
    homeQuranTitle: $("home-quran-title"),
    homeQuranStreakText: $("home-quran-streak-text"),
    homeQuranGoalText: $("home-quran-goal-text"),
    homeQuranStatus: $("home-quran-status"),
    homeQuranProgressBar: $("home-quran-progress-bar"),
    homeQuranMeta: $("home-quran-meta"),
    btnHomeQuranContinue: $("btn-home-quran-continue"),
    homeQuranBookmark: $("home-quran-bookmark"),
    homeReviewCard: $("home-review-card"),
    homeReviewTitle: $("home-review-title"),
    homeReviewMeta: $("home-review-meta"),
    btnHomeDrill: $("btn-home-drill"),
    btnHomeViewMistakes: $("btn-home-view-mistakes"),
    // Adhkar view
    btnAdhkarBack: $("btn-adhkar-back"),
    adhkarBackLabel: $("adhkar-back-label"),
    adhkarTopbarTitle: $("adhkar-topbar-title"),
    btnAdhkarSettings: $("btn-adhkar-settings"),
    adhkarCategoriesPanel: $("adhkar-categories-panel"),
    adhkarStreakText: $("adhkar-streak-text"),
    adhkarTodayDoneText: $("adhkar-today-done-text"),
    adhkarGrid: $("adhkar-grid"),
    adhkarReaderPanel: $("adhkar-reader-panel"),
    dhikrStepLabel: $("dhikr-step-label"),
    dhikrChapterTag: $("dhikr-chapter-tag"),
    dhikrCatProgressBar: $("dhikr-cat-progress-bar"),
    dhikrCard: $("dhikr-card"),
    dhikrRepeatPill: $("dhikr-repeat-pill"),
    dhikrDonePill: $("dhikr-done-pill"),
    dhikrText: $("dhikr-text"),
    dhikrReferenceBox: $("dhikr-reference-box"),
    dhikrReferenceText: $("dhikr-reference-text"),
    btnDhikrCount: $("btn-dhikr-count"),
    dhikrRingFill: $("dhikr-ring-fill"),
    dhikrRemainingNum: $("dhikr-remaining-num"),
    dhikrRemainingCaption: $("dhikr-remaining-caption"),
    btnDhikrPrev: $("btn-dhikr-prev"),
    btnDhikrNext: $("btn-dhikr-next"),
    btnDhikrResetCat: $("btn-dhikr-reset-cat"),
    adhkarCompletePanel: $("adhkar-complete-panel"),
    adhkarCompleteTitle: $("adhkar-complete-title"),
    adhkarCompleteSubtitle: $("adhkar-complete-subtitle"),
    adhkarCompleteStreak: $("adhkar-complete-streak"),
    btnCompleteToCats: $("btn-complete-to-cats"),
    btnCompleteRepeat: $("btn-complete-repeat"),
    btnCompleteHome: $("btn-complete-home"),
    // Quran view
    btnQuranBack: $("btn-quran-back"),
    btnQuranSettings: $("btn-quran-settings"),
    quranTopbarTitle: $("quran-topbar-title"),
    btnQuranJumpOpen: $("btn-quran-jump-open"),
    quranStreakText: $("quran-streak-text"),
    quranTodayCount: $("quran-today-count"),
    quranTodayLabel: $("quran-today-label"),
    quranTodayProgressBar: $("quran-today-progress-bar"),
    quranTodayBarText: $("quran-today-bar-text"),
    quranTodayBarState: $("quran-today-bar-state"),
    quranTodayProgressMini: $("quran-today-progress-bar-mini"),
    btnQuranComplete: $("btn-quran-complete"),
    quranTodayState: $("quran-today-state"),
    quranKhatmahCountBadge: $("quran-khatmah-count-badge"),
    quranKhatmahPercent: $("quran-khatmah-percent"),
    quranKhatmahGoalLabel: $("quran-khatmah-goal-label"),
    quranKhatmahProgressBar: $("quran-khatmah-progress-bar"),
    quranKhatmahMeta: $("quran-khatmah-meta"),
    btnQuranNewKhatmah: $("btn-quran-new-khatmah"),
    btnQuranPrev: $("btn-quran-prev"),
    btnQuranNext: $("btn-quran-next"),
    quranReaderStage: $("quran-reader-stage"),
    quranPageSheet: $("quran-page-sheet"),
    quranPageRibbon: $("quran-page-bookmark-ribbon"),
    quranToast: $("quran-toast"),
    quranPageIndicator: $("quran-page-indicator"),
    btnQuranFontDec: $("btn-quran-font-dec"),
    btnQuranFontInc: $("btn-quran-font-inc"),
    quranFontSizeLabel: $("quran-font-size-label"),
    quranJuzLabel: $("quran-juz-label"),
    quranBookmarkStatus: $("quran-bookmark-status"),
    quranJumpSheet: $("quran-jump-sheet"),
    quranJumpSearch: $("quran-jump-search"),
    quranJumpSearchResults: $("quran-jump-search-results"),
    quranJumpBrowse: $("quran-jump-browse"),
    quranJumpJuzList: $("quran-jump-juz-list"),
    quranJumpSurahList: $("quran-jump-surah-list"),
    quranJumpSurahCount: $("quran-jump-surah-count"),
    quranJumpPageInput: $("quran-jump-page-input"),
    btnQuranJumpPage: $("btn-quran-jump-page"),
    quranWirdSheet: $("quran-wird-sheet"),
    quranProgressTrigger: $("quran-progress-trigger"),
    quranPageSurahs: $("quran-page-surahs"),
    btnQuranMarkRead: $("btn-quran-mark-read"),
    quranPageActionNote: $("quran-page-action-note"),
    quranAyahTapBar: $("quran-ayah-tap-bar"),
    quranAyahTapLabel: $("quran-ayah-tap-label"),
    btnAyahBookmark: $("btn-ayah-bookmark"),
    btnAyahListen: $("btn-ayah-listen"),
    btnAyahPlayFrom: $("btn-ayah-play-from"),
    btnAyahRepeat: $("btn-ayah-repeat"),
    btnAyahTasmee: $("btn-ayah-tasmee"),
    btnAyahNote: $("btn-ayah-note"),
    btnAyahFavorite: $("btn-ayah-favorite"),
    btnAyahShare: $("btn-ayah-share"),
    btnAyahTapClose: $("btn-ayah-tap-close"),
    quranNoteSheet: $("quran-note-sheet"),
    quranNoteRef: $("quran-note-ref"),
    quranNoteAyah: $("quran-note-ayah"),
    quranNoteInput: $("quran-note-input"),
    btnQuranNoteSave: $("btn-quran-note-save"),
    btnQuranNoteDelete: $("btn-quran-note-delete"),
    quranSavedSheet: $("quran-saved-sheet"),
    quranSavedList: $("quran-saved-list"),
    btnSavedTabFav: $("btn-saved-tab-fav"),
    btnSavedTabNotes: $("btn-saved-tab-notes"),
    // Reader topbar
    btnReaderHome: $("btn-reader-home"),
    btnSurahTrigger: $("btn-surah-trigger"),
    topbarSurahName: $("topbar-surah-name"),
    topbarAyahRange: $("topbar-ayah-range"),
    topbarJuzPage: $("topbar-juz-page"),
    btnToggleHide: $("btn-toggle-hide"),
    hideIconSlot: $("hide-icon-slot"),
    btnReaderSettings: $("btn-reader-settings"),
    rangePopover: $("range-popover"),
    surahSelect: $("surah-select"),
    startAyah: $("start-ayah"),
    endAyah: $("end-ayah"),
    liveModeToggle: $("live-mode-toggle"),
    btnClosePopover: $("btn-close-popover"),
    basmalaHint: $("basmala-hint"),
    // Reader body
    drillBanner: $("drill-banner"),
    drillTitle: $("drill-title"),
    drillSubtitle: $("drill-subtitle"),
    drillCue: $("drill-cue"),
    btnDrillNext: $("btn-drill-next"),
    btnDrillExit: $("btn-drill-exit"),
    readerSurface: $("reader-surface"),
    selectedRangeTitle: $("selected-range-title"),
    mushafBasmala: $("mushaf-basmala"),
    mushafTextFlow: $("mushaf-text-flow"),
    liveWordDetailBox: $("live-word-detail-box"),
    liveHintLine: $("live-hint-line"),
    liveChunkWarning: $("live-chunk-warning"),
    micErrorBanner: $("mic-error-banner"),
    // Slim bottom bar
    readerBottomDock: $("reader-bottom-dock"),
    dockIdleRow: $("dock-idle-row"),
    dockLiveRow: $("dock-live-row"),
    btnDockHint: $("btn-dock-hint"),
    btnRecord: $("btn-record"),
    recordBtnLabel: $("record-btn-label"),
    audioFileInput: $("audio-file-input"),
    liveSaidWord: $("live-said-word"),
    liveNextWord: $("live-next-word"),
    recordTimer: $("record-timer"),
    btnLiveHint: $("btn-live-hint"),
    btnLiveSkip: $("btn-live-skip"),
    btnLiveStop: $("btn-live-stop"),
    btnLiveSoundToggle: $("btn-live-sound-toggle"),
    btnLiveClose: $("btn-live-close"),
    // Results
    resultsSection: $("results-section"),
    resultsTitle: $("results-title"),
    resultsSubtitle: $("results-subtitle"),
    scoreValue: $("score-value"),
    scoreBarAria: $("score-bar-aria"),
    scoreBarFill: $("score-bar-fill"),
    statsGrid: $("stats-grid"),
    similarSlipCard: $("similar-slip-card"),
    slipNoticeText: $("slip-notice-text"),
    slipExpectedTitle: $("slip-expected-title"),
    slipExpectedWords: $("slip-expected-words"),
    slipMatchedTitle: $("slip-matched-title"),
    slipMatchedWords: $("slip-matched-words"),
    wordDiffFlow: $("word-diff-flow"),
    wordDetailBox: $("word-detail-box"),
    notesPanel: $("notes-panel"),
    notesList: $("notes-list"),
    btnRetry: $("btn-retry"),
    btnListen: $("btn-listen"),
    listenBox: $("listen-box"),
    listenStatus: $("listen-status"),
    btnStopListen: $("btn-stop-listen"),
    ayahAudioPlayer: $("ayah-audio-player"),
    listenError: $("listen-error"),
    rawTranscriptionText: $("raw-transcription-text"),
    privacyConfirmation: $("privacy-confirmation"),
    // Subpages
    mistakesSummary: $("mistakes-summary"),
    mistakesList: $("mistakes-list"),
    btnDrillMistakes: $("btn-drill-mistakes"),
    btnClearMistakes: $("btn-clear-mistakes"),
    historyList: $("history-list"),
    btnClearHistory: $("btn-clear-history"),
    settingThreshold: $("setting-threshold"),
    thresholdDisplay: $("threshold-display"),
    settingHideText: $("setting-hide-text"),
    settingLiveSound: $("setting-live-sound"),
    btnTestSound: $("btn-test-sound"),
    settingSaveAudio: $("setting-save-audio"),
    settingAdhkarMorningReminder: $("setting-adhkar-morning-reminder"),
    settingAdhkarEveningReminder: $("setting-adhkar-evening-reminder"),
    settingAdhkarMorningTime: $("setting-adhkar-morning-time"),
    settingAdhkarEveningTime: $("setting-adhkar-evening-time"),
    settingFastingMonThuReminder: $("setting-fasting-mon-thu-reminder"),
    settingFastingMonThuTime: $("setting-fasting-mon-thu-time"),
    settingFridayKahfReminder: $("setting-friday-kahf-reminder"),
    settingFridayKahfTime: $("setting-friday-kahf-time"),
    settingFridaySalawatReminder: $("setting-friday-salawat-reminder"),
    settingFridaySalawatTime: $("setting-friday-salawat-time"),
    btnTestNotification: $("btn-test-notification"),
    btnNotifExactAlarm: $("btn-notif-exact-alarm"),
    btnNotifBattery: $("btn-notif-battery"),
    btnNotifSettings: $("btn-notif-settings"),
    btnNotifRefreshDiagnostics: $("btn-notif-refresh-diagnostics"),
    notifDiagnostics: $("notif-diagnostics"),
    healthNotificationsStatus: $("health-notifications-status"),
    healthExactStatus: $("health-exact-status"),
    healthBatteryStatus: $("health-battery-status"),
    healthOemStatus: $("health-oem-status"),
    btnHealthFixNotifications: $("btn-health-fix-notifications"),
    btnHealthFixExact: $("btn-health-fix-exact"),
    btnHealthFixBattery: $("btn-health-fix-battery"),
    btnHealthFixOem: $("btn-health-fix-oem"),
    btnTestReminderMinute: $("btn-test-reminder-minute"),
    testReminderStatus: $("test-reminder-status"),
    adhkarNotifStatus: $("adhkar-notif-status"),
    settingQuranMode: $("setting-quran-mode"),
    settingQuranGoalPagesWrap: $("setting-quran-goal-pages-wrap"),
    settingQuranGoalPages: $("setting-quran-goal-pages"),
    settingQuranKhatmahDaysWrap: $("setting-quran-khatmah-days-wrap"),
    settingQuranKhatmahDays: $("setting-quran-khatmah-days"),
    settingQuranReminder: $("setting-quran-reminder"),
    quranReminderTimeRow: $("quran-reminder-time-row"),
    settingQuranReminderTime: $("setting-quran-reminder-time"),
    settingQuranFollowupDelay: $("setting-quran-followup-delay"),
    quranNotifStatus: $("quran-notif-status"),
    settingAlertSensitivity: $("setting-alert-sensitivity"),
    settingReciter: $("setting-reciter"),
    sheikhPlayerBar: $("sheikh-player-bar"),
    sheikhPlayerTitle: $("sheikh-player-title"),
    sheikhPlayerStatus: $("sheikh-player-status"),
    btnSheikhReciterPicker: $("btn-sheikh-reciter-picker"),
    sheikhReciterLabel: $("sheikh-reciter-label"),
    reciterPickerSheet: $("reciter-picker-sheet"),
    btnCloseReciterSheet: $("btn-close-reciter-sheet"),
    reciterSearchInput: $("reciter-search-input"),
    reciterPickerList: $("reciter-picker-list"),
    btnSheikhPlayPause: $("btn-sheikh-play-pause"),
    btnSheikhContinuous: $("btn-sheikh-continuous"),
    sheikhRepeatSelect: $("sheikh-repeat-select"),
    sheikhSpeedSelect: $("sheikh-speed-select"),
    btnSheikhStop: $("btn-sheikh-stop"),
    btnCalibrateMic: $("btn-calibrate-mic"),
    btnExportFalseAlarms: $("btn-export-false-alarms"),
    btnPrivacyRefresh: $("btn-privacy-refresh"),
    btnPrivacyWipe: $("btn-privacy-wipe"),
    privacyStorageSize: $("privacy-storage-size"),
    privacyStorageCounts: $("privacy-storage-counts"),
    privacyConfirmBox: $("privacy-confirm-box"),
    btnPrivacyWipeConfirm: $("btn-privacy-wipe-confirm"),
    btnPrivacyWipeCancel: $("btn-privacy-wipe-cancel"),
    privacyWipeStatus: $("privacy-wipe-status"),
    micCalibrationStatus: $("mic-calibration-status"),
    desktopUpdateBlock: $("desktop-update-block"),
    btnDesktopCheckUpdate: $("btn-desktop-check-update"),
    desktopUpdateStatus: $("desktop-update-status"),
    btnSaveSettings: $("btn-save-settings"),
    settingsSavedMsg: $("settings-saved-msg"),
  };

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text ?? "";
    return div.innerHTML;
  }

  function formatDuration(sec) {
    const s = Math.max(0, Math.floor(sec));
    return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }

  // Visible reason when a disabled control is tapped/clicked (never a silent dead tap).
  document.addEventListener(
    "pointerdown",
    (ev) => {
      const disabledBtn = ev.target && ev.target.closest ? ev.target.closest("button:disabled, [aria-disabled='true']") : null;
      if (!disabledBtn) return;
      const reason = disabledBtn.dataset.disabledReason || disabledBtn.title || "هذا الزر غير متاح الآن";
      if (reason) showTransientToast(reason);
    },
    true
  );

  // ---------- Theme ----------
  function applyTheme(theme) {
    const clean = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", clean);
    try { localStorage.setItem("tasmee3_theme", clean); } catch (_) {}
    els.themeSlots.forEach((slot) => {
      slot.innerHTML = clean === "dark" ? ICON_SUN : ICON_MOON;
    });
  }

  function initTheme() {
    const paramTheme = new URLSearchParams(window.location.search).get("theme");
    if (paramTheme === "light" || paramTheme === "dark") {
      applyTheme(paramTheme);
      return;
    }
    let saved = "light";
    try { saved = localStorage.getItem("tasmee3_theme") || "light"; } catch (_) {}
    applyTheme(saved);
  }

  els.themeBtns.forEach((btn) =>
    btn.addEventListener("click", () => {
      applyTheme((document.documentElement.getAttribute("data-theme") || "light") === "dark" ? "light" : "dark");
    })
  );

  // ---------- View Routing ----------
  function showView(viewName, { pushPrev = true, skipQuranLoad = false } = {}) {
    const valid = ["home", "reader", "adhkar", "quran", "log", "mistakes", "history", "salawat", "tasbih", "qibla", "hadiths", "settings"];
    let target = valid.includes(viewName) ? viewName : "home";
    if (
      pushPrev &&
      state.currentView !== target &&
      (state.currentView === "home" || state.currentView === "reader" || state.currentView === "adhkar" || state.currentView === "quran")
    ) {
      state.prevView = state.currentView;
    }
    // Map legacy "history" / "mistakes" targets onto unified "log" view («أخطائي»)
    let logSubTab = null;
    if (target === "history") {
      target = "log";
      logSubTab = "sessions";
    } else if (target === "mistakes") {
      target = "log";
      logSubTab = "mistakes";
    }
    state.currentView = target;
    els.viewHome.classList.toggle("hidden", target !== "home");
    els.viewReader.classList.toggle("hidden", target !== "reader");
    els.viewAdhkar.classList.toggle("hidden", target !== "adhkar");
    els.viewQuran.classList.toggle("hidden", target !== "quran");
    if (els.viewLog) els.viewLog.classList.toggle("hidden", target !== "log");
    if (els.viewSalawat) els.viewSalawat.classList.toggle("hidden", target !== "salawat");
    const viewTasbih = $("view-tasbih");
    if (viewTasbih) viewTasbih.classList.toggle("hidden", target !== "tasbih");
    const viewQibla = $("view-qibla");
    if (viewQibla) viewQibla.classList.toggle("hidden", target !== "qibla");
    const viewHadiths = $("view-hadiths");
    if (viewHadiths) viewHadiths.classList.toggle("hidden", target !== "hadiths");
    if (target !== "qibla" && typeof window.__stopQiblaSensor === "function") {
      window.__stopQiblaSensor();
    }
    els.viewSettings.classList.toggle("hidden", target !== "settings");
    closeRangePopover();
    document.body.classList.toggle("quran-open", target === "quran");
    if (target !== "quran") closeQuranSheets();

    if (target === "home") {
      refreshHomeCards();
    } else if (target === "adhkar") {
      if (state.adhkarSubView === "categories") {
        ensureAdhkarCategoriesForView();
      }
    } else if (target === "quran") {
      scheduleQuranFit();
      if (!skipQuranLoad) {
        if (state.quranWird) refreshQuranDashboard();
        if (state.quranPage) {
          refreshQuranPageControls();
        } else {
          loadQuranPage((state.quranWird && state.quranWird.bookmark && state.quranWird.bookmark.page) || 1, {
            saveBookmark: false,
            restoreBookmark: true,
          });
        }
        if (state.quranWird && state.quranWird.day_date !== localDayStr()) {
          loadQuranWird();
        }
      }
    } else if (target === "log") {
      setLogTab(logSubTab || state.logActiveTab || "sessions");
    } else if (target === "settings") {
      loadPrivacyStorage();
    }
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  function setLogTab(tab) {
    const active = tab === "mistakes" ? "mistakes" : "sessions";
    state.logActiveTab = active;
    if (els.btnLogTabSessions) {
      els.btnLogTabSessions.classList.toggle("is-active", active === "sessions");
      els.btnLogTabSessions.setAttribute("aria-selected", active === "sessions" ? "true" : "false");
    }
    if (els.btnLogTabMistakes) {
      els.btnLogTabMistakes.classList.toggle("is-active", active === "mistakes");
      els.btnLogTabMistakes.setAttribute("aria-selected", active === "mistakes" ? "true" : "false");
    }
    if (els.logPanelSessions) els.logPanelSessions.classList.toggle("hidden", active !== "sessions");
    if (els.logPanelMistakes) els.logPanelMistakes.classList.toggle("hidden", active !== "mistakes");
    if (active === "mistakes") {
      if (state.mistakesData) renderMistakesList();
      loadMistakes();
    } else {
      if (state.recentHistory && state.recentHistory.length) renderHistoryList(state.recentHistory);
      loadHistory();
    }
  }

  els.btnHomeQuran.addEventListener("click", () => openQuranView());
  els.btnHomeAdhkar.addEventListener("click", () => {
    setAdhkarSubView("categories");
    showView("adhkar");
  });
  if (els.btnHomeLog) els.btnHomeLog.addEventListener("click", () => showView("log"));
  if (els.btnLogTabSessions) els.btnLogTabSessions.addEventListener("click", () => setLogTab("sessions"));
  if (els.btnLogTabMistakes) els.btnLogTabMistakes.addEventListener("click", () => setLogTab("mistakes"));
  els.btnHomeSettings.addEventListener("click", () => showView("settings"));
  els.btnAdhkarSettings.addEventListener("click", () => showView("settings"));
  els.btnQuranBack.addEventListener("click", () => showView(state.prevView || "home", { pushPrev: false }));
  els.btnQuranSettings.addEventListener("click", () => showView("settings"));
  els.btnReaderHome.addEventListener("click", () => {
    if (state.isRecording) return;
    setResultsViewActive(false);
    showView("home");
  });
  els.btnReaderSettings.addEventListener("click", () => showView("settings"));
  els.backBtns.forEach((btn) => btn.addEventListener("click", () => showView(state.prevView || "home", { pushPrev: false })));

  // ---------- Home Screen: Search, Quick Picks, Continue & Today's Review ----------
  function normalizeSearchAr(s) {
    return String(s || "")
      .toLowerCase()
      .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
      .replace(/[\u064B-\u065F\u0670]/g, "")
      .replace(/[أإآٱ]/g, "ا")
      .replace(/ى/g, "ي")
      .replace(/ة/g, "ه")
      .replace(/^(سوره|سورة)\s+/, "")
      .replace(/[،,]+/g, " ")
      .trim();
  }

  function renderSurahDropdown(query) {
    const q = normalizeSearchAr(query);
    const qNoAl = q.replace(/^ال/, "");
    const matches = state.surahs
      .filter((s) => {
        if (!q) return true;
        const nameNorm = normalizeSearchAr(s.name_ar);
        const nameNoAl = nameNorm.replace(/^ال/, "");
        return (
          String(s.number).startsWith(q) ||
          nameNorm.includes(q) ||
          (qNoAl && nameNoAl.includes(qNoAl)) ||
          s.tname.toLowerCase().includes(q) ||
          s.ename.toLowerCase().includes(q)
        );
      })
      .slice(0, 14);

    if (matches.length === 0) {
      els.homeSurahDropdown.innerHTML = `<div style="padding:12px;text-align:center;color:var(--text-muted);font-size:0.86rem;">لم يُعثر على سورة مطابقة</div>`;
      els.homeSurahDropdown.classList.remove("hidden");
      return;
    }

    els.homeSurahDropdown.innerHTML = matches
      .map(
        (s) => `
          <button type="button" class="surah-dd-item" data-surah="${s.number}">
            <span class="surah-dd-right">
              <span class="surah-dd-num">${toArabicDigits(s.number)}</span>
              <span class="surah-dd-name">سورة ${escapeHtml(s.name_ar)}</span>
            </span>
            <span class="surah-dd-meta">${toArabicDigits(s.ayah_count)} آية • ${s.revelation_type === "Meccan" ? "مكية" : "مدنية"}</span>
          </button>
        `
      )
      .join("");
    els.homeSurahDropdown.classList.remove("hidden");

    els.homeSurahDropdown.querySelectorAll(".surah-dd-item").forEach((item) => {
      item.addEventListener("click", () => {
        const sNum = Number(item.dataset.surah);
        const sObj = state.surahs.find((x) => x.number === sNum);
        const end = sObj ? Math.min(sObj.ayah_count, sObj.ayah_count <= 20 ? sObj.ayah_count : 10) : 7;
        els.homeSurahDropdown.classList.add("hidden");
        els.homeSurahSearch.value = "";
        openReaderWithRange(sNum, 1, end);
      });
    });
  }

  els.homeSurahSearch.addEventListener("focus", () => renderSurahDropdown(els.homeSurahSearch.value));
  els.homeSurahSearch.addEventListener("input", () => renderSurahDropdown(els.homeSurahSearch.value));
  els.homeSurahSearch.addEventListener("keyup", () => renderSurahDropdown(els.homeSurahSearch.value));
  els.homeSurahSearch.addEventListener("compositionupdate", (ev) => {
    const val = (els.homeSurahSearch.value || "") + (ev.data || "");
    renderSurahDropdown(val);
  });
  document.addEventListener("click", (ev) => {
    if (!ev.target.closest(".home-search-wrap")) {
      els.homeSurahDropdown.classList.add("hidden");
    }
    if (!ev.target.closest("#range-popover") && !ev.target.closest("#btn-surah-trigger")) {
      closeRangePopover();
    }
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      els.homeSurahDropdown.classList.add("hidden");
      closeRangePopover();
      closeQuranSheets();
      const menuPopover = $("quran-menu-popover");
      const menuBtn = $("btn-quran-menu");
      if (menuPopover && !menuPopover.classList.contains("hidden")) {
        menuPopover.classList.add("hidden");
        if (menuBtn) menuBtn.setAttribute("aria-expanded", "false");
      }
    }
  });

  function bindWordActivation(el, handler) {
    el.addEventListener("click", handler);
    el.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        handler();
      }
    });
  }

  function setAudioObjectUrl(audioEl, blob) {
    if (audioEl.dataset.objUrl) {
      try { URL.revokeObjectURL(audioEl.dataset.objUrl); } catch (_) {}
    }
    const url = URL.createObjectURL(blob);
    audioEl.dataset.objUrl = url;
    audioEl.src = url;
  }

  function clearAudioObjectUrl(audioEl) {
    if (audioEl.dataset.objUrl) {
      try { URL.revokeObjectURL(audioEl.dataset.objUrl); } catch (_) {}
      delete audioEl.dataset.objUrl;
    }
    audioEl.removeAttribute("src");
  }

  els.quickChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      openReaderWithRange(
        Number(chip.dataset.surah),
        Number(chip.dataset.start),
        Number(chip.dataset.end)
      );
    });
  });

  function saveLastPosition(surah, start, end) {
    try {
      localStorage.setItem("tasmee3_last_range", JSON.stringify({ surah, start, end }));
    } catch (_) {}
  }

  function getContinueTarget() {
    if (state.recentHistory && state.recentHistory.length > 0) {
      const latest = state.recentHistory[0];
      return {
        surah: latest.surah,
        start: latest.start_ayah,
        end: latest.end_ayah,
        score: latest.score,
        surahName: latest.surah_name_ar,
      };
    }
    try {
      const raw = localStorage.getItem("tasmee3_last_range");
      if (raw) {
        const parsed = JSON.parse(raw);
        const sObj = state.surahs.find((s) => s.number === parsed.surah);
        if (sObj) {
          return {
            surah: parsed.surah,
            start: parsed.start,
            end: parsed.end,
            score: null,
            surahName: sObj.name_ar,
          };
        }
      }
    } catch (_) {}
    return { surah: 1, start: 1, end: 7, score: null, surahName: "الفاتحة" };
  }

  function arabicWordsCount(n) {
    const num = Number(n) || 0;
    if (num === 1) return "كلمة واحدة تحتاج مراجعة";
    if (num === 2) return "كلمتان تحتاجان مراجعة";
    if (num >= 3 && num <= 10) return `${toArabicDigits(num)} كلمات تحتاج مراجعة`;
    return `${toArabicDigits(num)} كلمة تحتاج مراجعة`;
  }

  function refreshHomeCards() {
    const cont = getContinueTarget();
    const sObj = state.surahs.find((s) => s.number === cont.surah);
    const name = cont.surahName || (sObj ? sObj.name_ar : "الفاتحة");
    els.homeContinueTitle.textContent = `سورة ${name}`;
    const rangeStr =
      cont.start === cont.end
        ? `الآية ${toArabicDigits(cont.start)}`
        : `الآيات ${toArabicDigits(cont.start)} – ${toArabicDigits(cont.end)}`;
    els.homeContinueMeta.textContent =
      cont.score != null
        ? `${rangeStr} • آخر نتيجة: ${cont.score} / 100`
        : `${rangeStr} • ابدأ التسميع في أي وقت`;

    const m = state.mistakesData;
    const totalUnique = m ? m.total_unique_mistakes || 0 : 0;
    if (totalUnique > 0) {
      const badgeTxt = toArabicDigits(totalUnique);
      els.homeMistakesBadge.textContent = badgeTxt;
      els.homeMistakesBadge.classList.remove("hidden");
      if (els.logMistakesTabBadge) {
        els.logMistakesTabBadge.textContent = badgeTxt;
        els.logMistakesTabBadge.classList.remove("hidden");
      }
    } else {
      els.homeMistakesBadge.classList.add("hidden");
      if (els.logMistakesTabBadge) els.logMistakesTabBadge.classList.add("hidden");
    }

    refreshHomeWirdCard();
    refreshHomeQuranCard();
  }

  els.btnHomeQuranContinue.addEventListener("click", () => openQuranView());

  els.btnHomeContinue.addEventListener("click", () => {
    const cont = getContinueTarget();
    openReaderWithRange(cont.surah, cont.start, cont.end);
  });

  if (els.btnHomeDrill) els.btnHomeDrill.addEventListener("click", () => startMistakesDrill(null));
  if (els.btnHomeViewMistakes) els.btnHomeViewMistakes.addEventListener("click", () => showView("mistakes"));

  async function openReaderWithRange(surahNum, startAyah, endAyah) {
    state.currentSurah = surahNum;
    state.startAyah = startAyah;
    state.endAyah = endAyah;
    const sObj = state.surahs.find((s) => s.number === surahNum);
    if (sObj) {
      els.surahSelect.value = String(surahNum);
      populateAyahSelect(els.startAyah, sObj.ayah_count, startAyah);
      populateAyahSelect(els.endAyah, sObj.ayah_count, endAyah);
      if (els.topbarSurahName && sObj.name_ar) {
        els.topbarSurahName.textContent = `سورة ${sObj.name_ar}`;
      }
    }
    saveLastPosition(surahNum, startAyah, endAyah);
    setResultsViewActive(false);
    showView("reader");
    await loadSelectedAyat();
  }

  // ---------- Reader Topbar Popover ----------
  function closeRangePopover() {
    els.rangePopover.classList.add("hidden");
    els.btnSurahTrigger.setAttribute("aria-expanded", "false");
  }

  els.btnSurahTrigger.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const open = els.rangePopover.classList.contains("hidden");
    els.rangePopover.classList.toggle("hidden", !open);
    els.btnSurahTrigger.setAttribute("aria-expanded", open ? "true" : "false");
  });
  els.btnClosePopover.addEventListener("click", closeRangePopover);

  els.liveModeToggle.addEventListener("change", () => {
    state.liveMode = els.liveModeToggle.checked;
    try { localStorage.setItem("tasmee3_live_mode", state.liveMode ? "1" : "0"); } catch (_) {}
  });

  // ---------- Hide / Show Text Mode (Zero Layout Jump) ----------
  function setHiddenMode(hidden) {
    state.isHiddenMode = hidden;
    els.btnToggleHide.classList.toggle("active", hidden);
    els.hideIconSlot.innerHTML = hidden ? ICON_EYE_OFF : ICON_EYE;
    els.btnToggleHide.title = hidden ? "إظهار النص" : "إخفاء النص للحفظ";
    if (!state.liveSessionId) {
      renderMushafWords(null);
    }
  }

  els.btnToggleHide.addEventListener("click", () => setHiddenMode(!state.isHiddenMode));

  // ---------- Results View Visibility ----------
  function setResultsViewActive(active) {
    els.resultsSection.classList.toggle("hidden", !active);
    els.readerSurface.classList.toggle("hidden", active);
    els.readerBottomDock.classList.toggle("hidden", active);
  }

  // ---------- Render Flowing Mushaf Text (ZERO Boxes / ZERO Word Cards) ----------
  function renderMushafWords(liveState) {
    const words = state.currentWords || [];
    els.mushafTextFlow.innerHTML = "";
    if (words.length === 0) return;

    const liveSlots = liveState ? liveState.words || [] : null;
    const pointerIdx = liveState ? liveState.pointer : null;

    words.forEach((w, idx) => {
      const slot = liveSlots ? liveSlots[idx] : null;
      const span = document.createElement("span");
      span.dataset.index = String(idx);

      let cls = "mw";
      let tappablePayload = null;

      if (slot) {
        if (slot.status === "correct") {
          cls += " mw-correct";
          if (slot.self_corrected) {
            cls += " mw-self-corrected mw-tappable";
            tappablePayload = {
              status: "correct",
              expected: w.text,
              actual: slot.actual || w.text,
              surah: w.surah,
              ayah: w.ayah,
              confidence: slot.confidence,
              diacritic_diffs: [],
              self_corrected: true,
              note_ar: slot.note_ar || "صححتها بنفسك",
            };
          }
        } else if (slot.status === "hinted") {
          cls += " mw-hinted mw-tappable";
          tappablePayload = {
            status: "hinted",
            expected: w.text,
            actual: slot.actual,
            surah: w.surah,
            ayah: w.ayah,
            confidence: slot.confidence,
            diacritic_diffs: [],
          };
        } else if (slot.status === "diacritic_possible") {
          cls += " mw-amber mw-tappable";
          tappablePayload = {
            status: "diacritic_possible",
            expected: w.text,
            actual: slot.actual,
            surah: w.surah,
            ayah: w.ayah,
            confidence: slot.confidence,
            diacritic_diffs: slot.diacritic_diffs || [],
            note_ar: slot.note_ar || null,
            harakat_reason: slot.harakat_reason || null,
          };
        } else if (slot.status === "uncertain") {
          cls += " mw-amber mw-tappable";
          tappablePayload = {
            status: "uncertain",
            expected: w.text,
            actual: slot.actual,
            surah: w.surah,
            ayah: w.ayah,
            confidence: slot.confidence,
            diacritic_diffs: [],
          };
        } else if (slot.status === "error" || slot.status === "missing") {
          cls += slot.status === "missing" ? " mw-missing mw-tappable" : " mw-error mw-tappable";
          tappablePayload = {
            status: slot.status === "error" ? "substituted" : "missing",
            expected: w.text,
            actual: slot.actual,
            surah: w.surah,
            ayah: w.ayah,
            confidence: slot.confidence,
            diacritic_diffs: [],
          };
        } else {
          // Unreached word in live mode
          if (state.isHiddenMode) cls += " mw-hidden";
          if (idx === pointerIdx) cls += " mw-next";
        }
      } else {
        // Static / study reading view
        if (state.studyHintedIndices.has(idx)) {
          cls += " mw-hinted mw-tappable";
          tappablePayload = {
            status: "hinted",
            expected: w.text,
            actual: null,
            surah: w.surah,
            ayah: w.ayah,
            confidence: null,
            diacritic_diffs: [],
          };
        } else if (state.isHiddenMode && !state.studyRevealedIndices.has(idx)) {
          cls += " mw-hidden";
          const firstHidden = words.findIndex(
            (_, k) => !state.studyRevealedIndices.has(k) && !state.studyHintedIndices.has(k)
          );
          if (idx === firstHidden) cls += " mw-next";
        }
      }

      span.className = cls;
      span.textContent = w.text;
      if (slot && slot.self_corrected) {
        const selfNote = document.createElement("span");
        selfNote.className = "mw-self-note";
        selfNote.textContent = "صححتها بنفسك";
        span.appendChild(selfNote);
        span.title = "صححتها بنفسك";
        span.setAttribute("aria-label", `${w.text} — صححتها بنفسك`);
      }
      if (cls.includes("mw-hidden")) {
        span.setAttribute("aria-label", "كلمة مخفية");
      }
      if (tappablePayload) {
        span.setAttribute("role", "button");
        span.setAttribute("tabindex", "0");
        bindWordActivation(span, () =>
          openWordDetailWithAudio(els.liveWordDetailBox, tappablePayload, true)
        );
      }
      if (w.is_ayah_end) {
        const pair = document.createElement("span");
        pair.className = "ayah-end-pair";
        pair.appendChild(span);
        pair.appendChild(document.createTextNode("\u00A0"));
        const medWrap = document.createElement("span");
        medWrap.innerHTML = ayahMedallionSvg(w.ayah).trim();
        pair.appendChild(medWrap.firstChild);
        els.mushafTextFlow.appendChild(pair);
        els.mushafTextFlow.appendChild(document.createTextNode(" "));
      } else {
        els.mushafTextFlow.appendChild(span);
        els.mushafTextFlow.appendChild(document.createTextNode(" "));
      }
    });
  }

  // ---------- Model Status & First-Run Download ----------
  async function checkModelStatus() {
    try {
      const res = await fetch("/api/model/status");
      applyModelStatus(await res.json());
    } catch (_) {}
  }

  function setDisabledWithReason(btn, disabled, reason) {
    if (!btn) return;
    btn.disabled = Boolean(disabled);
    if (disabled) {
      btn.title = reason || "";
      btn.setAttribute("aria-disabled", "true");
      if (reason) btn.dataset.disabledReason = reason;
    } else {
      btn.title = "";
      btn.setAttribute("aria-disabled", "false");
      delete btn.dataset.disabledReason;
    }
  }

  function refreshEngineControlState() {
    const loading = !state.modelReady;
    const reason = "المحرك قيد التجهيز — انتظر انتهاء تحميل النموذج";
    document.documentElement.dataset.engineState = loading ? "loading" : "ready";
    document.querySelectorAll("[data-needs-engine]").forEach((el) => {
      if (el === els.btnRecord) return;
      if (loading) setDisabledWithReason(el, true, reason);
      else if (!el.dataset.busy) setDisabledWithReason(el, false, "");
    });
    setDisabledWithReason(els.btnRecord, loading || state.isChecking || state.isRecording, loading ? reason : "");
    document.querySelectorAll(".requires-engine-reason").forEach((el) => {
      el.textContent = loading ? reason : "";
      el.classList.toggle("hidden", !loading);
    });
  }

  function applyModelStatus(data) {
    state.modelReady = data.status === "ready";
    if (state.modelReady) {
      els.modelBanner.classList.add("hidden");
      refreshEngineControlState();
      if (state.modelPollHandle) {
        clearInterval(state.modelPollHandle);
        state.modelPollHandle = null;
      }
      return;
    }

    els.modelBanner.classList.remove("hidden");
    refreshEngineControlState();

    if (data.status === "downloading" || data.status === "verifying") {
      els.btnDownloadModel.disabled = true;
      els.btnDownloadModel.textContent = "جارٍ التحميل...";
      els.modelProgressWrap.classList.remove("hidden");
      const pct = Math.min(100, Math.max(0, Number(data.percent || 0)));
      els.modelProgressBar.style.width = `${pct}%`;
      els.modelProgressPct.textContent = `${pct.toFixed(1)}%`;
      const dlMb = ((data.downloaded_bytes || 0) / (1024 * 1024)).toFixed(1);
      const totMb = ((data.total_bytes || 24594952) / (1024 * 1024)).toFixed(1);
      els.modelProgressLabel.textContent =
        data.status === "verifying"
          ? "جارٍ التحقق من سلامة الملف (SHA-256)..."
          : `تم تحميل ${dlMb} من ${totMb} ميجابايت`;
      if (!state.modelPollHandle) {
        state.modelPollHandle = setInterval(checkModelStatus, 700);
      }
    } else if (data.status === "error") {
      els.btnDownloadModel.disabled = false;
      els.btnDownloadModel.textContent = "إعادة المحاولة";
      els.modelErrorMsg.textContent = `تعذر تحميل النموذج: ${data.error || "خطأ غير معروف"}`;
      els.modelErrorMsg.classList.remove("hidden");
    } else {
      els.btnDownloadModel.disabled = false;
      els.btnDownloadModel.textContent = "تحميل النموذج";
      els.modelProgressWrap.classList.add("hidden");
      els.modelErrorMsg.classList.add("hidden");
    }
  }

  els.btnDownloadModel.addEventListener("click", async () => {
    els.modelErrorMsg.classList.add("hidden");
    const res = await fetch("/api/model/download", { method: "POST" });
    applyModelStatus(await res.json());
  });

  // ---------- Surah & Ayah Selection ----------
  function populateSurahSelect() {
    els.surahSelect.innerHTML = "";
    for (const s of state.surahs) {
      const opt = document.createElement("option");
      opt.value = String(s.number);
      opt.textContent = `${s.number}. سورة ${s.name_ar} (${s.ayah_count} آية)`;
      els.surahSelect.appendChild(opt);
    }
    els.surahSelect.value = String(state.currentSurah);
  }

  function populateAyahSelect(selectEl, maxAyah, selectedVal) {
    selectEl.innerHTML = "";
    for (let i = 1; i <= maxAyah; i++) {
      const opt = document.createElement("option");
      opt.value = String(i);
      opt.textContent = `الآية ${toArabicDigits(i)}`;
      selectEl.appendChild(opt);
    }
    selectEl.value = String(Math.min(Math.max(1, selectedVal), maxAyah));
  }

  function renderSelectedAyatData(data) {
    state.currentSurah = data.surah;
    state.startAyah = data.start_ayah;
    state.endAyah = data.end_ayah;
    state.currentJuz = data.juz || 1;
    state.currentPage = data.page || 1;
    state.currentEndPage = data.end_page || state.currentPage;
    state.currentWords = data.words || [];
    state.studyRevealedIndices.clear();
    state.studyHintedIndices.clear();

    const rangeShort =
      data.start_ayah === data.end_ayah
        ? toArabicDigits(data.start_ayah)
        : `${toArabicDigits(data.start_ayah)}–${toArabicDigits(data.end_ayah)}`;
    els.topbarSurahName.textContent = `سورة ${data.name_ar}`;
    els.topbarAyahRange.textContent = rangeShort;
    els.selectedRangeTitle.textContent = `سورة ${data.name_ar}`;

    const pageText =
      state.currentEndPage && state.currentEndPage !== state.currentPage
        ? `صفحة ${toArabicDigits(state.currentPage)}–${toArabicDigits(state.currentEndPage)}`
        : `صفحة ${toArabicDigits(state.currentPage)}`;
    els.topbarJuzPage.textContent = `الجزء ${toArabicDigits(state.currentJuz)} • ${pageText}`;

    if (data.has_optional_basmala) {
      els.mushafBasmala.classList.remove("hidden");
      els.basmalaHint.textContent = "البسملة في بداية السورة اختيارية ولن تُحتسب خطأً إن قرأتها أو تركتها.";
      els.basmalaHint.classList.remove("hidden");
    } else {
      els.mushafBasmala.classList.add("hidden");
      els.basmalaHint.classList.add("hidden");
    }

    renderMushafWords(null);
  }

  async function loadSelectedAyat() {
    const s = Number(els.surahSelect.value) || 1;
    const start = Number(els.startAyah.value) || 1;
    let end = Number(els.endAyah.value) || start;
    if (end < start) {
      end = start;
      els.endAyah.value = String(end);
    }
    const offsetParam = state.drillActive && state.drillWordOffset > 0 ? `&start_word_offset=${state.drillWordOffset}` : "";
    const res = await fetch(`/api/ayat?surah=${s}&start=${start}&end=${end}${offsetParam}`);
    if (!res.ok) return;
    const data = await res.json();
    saveLastPosition(data.surah, data.start_ayah, data.end_ayah);
    renderSelectedAyatData(data);
  }

  els.surahSelect.addEventListener("change", () => {
    const sNum = Number(els.surahSelect.value);
    const surah = state.surahs.find((s) => s.number === sNum);
    if (!surah) return;
    const defaultEnd = Math.min(surah.ayah_count, surah.ayah_count <= 20 ? surah.ayah_count : 10);
    populateAyahSelect(els.startAyah, surah.ayah_count, 1);
    populateAyahSelect(els.endAyah, surah.ayah_count, defaultEnd);
    setResultsViewActive(false);
    loadSelectedAyat();
  });

  els.startAyah.addEventListener("change", () => {
    const start = Number(els.startAyah.value);
    if (Number(els.endAyah.value) < start) els.endAyah.value = String(start);
    setResultsViewActive(false);
    loadSelectedAyat();
  });

  els.endAyah.addEventListener("change", () => {
    if (Number(els.endAyah.value) < Number(els.startAyah.value)) {
      els.startAyah.value = els.endAyah.value;
    }
    setResultsViewActive(false);
    loadSelectedAyat();
  });

  // ---------- 16 kHz Mono PCM WAV Encoder ----------
  function downsampleBuffer(buffer, sampleRate, outSampleRate) {
    if (outSampleRate >= sampleRate) return buffer;
    const ratio = sampleRate / outSampleRate;
    const newLength = Math.round(buffer.length / ratio);
    const result = new Float32Array(newLength);
    let offsetResult = 0;
    let offsetBuffer = 0;
    while (offsetResult < result.length) {
      const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
      let accum = 0;
      let count = 0;
      for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i++) {
        accum += buffer[i];
        count++;
      }
      result[offsetResult] = count > 0 ? accum / count : 0;
      offsetResult++;
      offsetBuffer = nextOffsetBuffer;
    }
    return result;
  }

  function encodeWav16kMono(float32Chunks, inputSampleRate) {
    let totalLen = 0;
    for (const c of float32Chunks) totalLen += c.length;
    const merged = new Float32Array(totalLen);
    let offset = 0;
    for (const c of float32Chunks) {
      merged.set(c, offset);
      offset += c.length;
    }
    const targetRate = 16000;
    const samples = downsampleBuffer(merged, inputSampleRate, targetRate);
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const writeStr = (pos, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(pos + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, targetRate, true);
    view.setUint32(28, targetRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, samples.length * 2, true);

    let idx = 44;
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(idx, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      idx += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  // ---------- Local WebAudio Soft Alert Sound ----------
  // Browsers only allow AudioContext to start/resume inside a user gesture. Create and
  // unlock it synchronously on the "سمّع" click, then schedule each beep only after the
  // context is actually running so early mistakes are never silent.
  function ensureAlertAudioContext() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      if (!state.alertAudioCtx || state.alertAudioCtx.state === "closed") {
        state.alertAudioCtx = new AudioCtx();
        state.alertBeepNextAt = 0;
      }
      return state.alertAudioCtx;
    } catch (_) {
      return null;
    }
  }

  function unlockLiveAlertAudio() {
    const ctx = ensureAlertAudioContext();
    if (ctx && ctx.state !== "running") {
      try {
        ctx.resume().catch(() => {});
      } catch (_) {}
    }
    return ctx;
  }

  function scheduleAlertBeep(ctx) {
    try {
      const now = Math.max(ctx.currentTime + 0.01, state.alertBeepNextAt || 0);
      state.alertBeepNextAt = now + 0.22;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(480, now);
      osc.frequency.exponentialRampToValueAtTime(360, now + 0.16);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.16, now + 0.018);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.17);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.18);
    } catch (_) {}
  }

  function playLiveAlertSound(forceTest = false) {
    if (!forceTest && state.settings.live_alert_sound === false) return;
    const ctx = ensureAlertAudioContext();
    if (!ctx) return;
    if (ctx.state === "running") {
      scheduleAlertBeep(ctx);
      return;
    }
    try {
      const resumed = ctx.resume();
      if (resumed && typeof resumed.then === "function") {
        resumed
          .then(() => {
            if (ctx.state === "running") scheduleAlertBeep(ctx);
            else scheduleAlertBeep(ctx);
          })
          .catch(() => {});
      } else {
        scheduleAlertBeep(ctx);
      }
    } catch (_) {}
  }

  // ---------- Live Mode Rendering & Non-Blocking Overlapping Chunk Queue ----------
  function syncLiveSoundButton() {
    const on = state.settings.live_alert_sound !== false;
    els.btnLiveSoundToggle.classList.toggle("active", on);
    els.btnLiveSoundToggle.innerHTML = on ? ICON_VOL_ON : ICON_VOL_OFF;
    els.btnLiveSoundToggle.title = on ? "إيقاف صوت التنبيه" : "تشغيل صوت التنبيه";
  }

  function showLiveChunkWarning(msg) {
    els.liveChunkWarning.textContent = msg;
    els.liveChunkWarning.classList.remove("hidden");
  }

  function clearLiveChunkWarning() {
    els.liveChunkWarning.classList.add("hidden");
    els.liveChunkWarning.textContent = "";
  }

  function renderLiveState(liveState) {
    if (!liveState) return;
    state.liveLastState = liveState;

    els.readerBottomDock.classList.add("is-live");
    els.dockIdleRow.classList.add("hidden");
    els.dockLiveRow.classList.remove("hidden");
    syncLiveSoundButton();

    els.liveSaidWord.textContent = liveState.last_spoken_word || "—";
    const ptr = liveState.pointer || 0;
    const total = liveState.total_words || 0;
    if (ptr >= total) {
      els.liveNextWord.textContent = "اكتملت الآيات";
    } else {
      const nextSlot = (liveState.words || [])[ptr];
      const nextWordObj = state.currentWords[ptr];
      if (!state.isHiddenMode || (nextSlot && nextSlot.revealed)) {
        els.liveNextWord.textContent = (nextSlot && nextSlot.expected) || (nextWordObj && nextWordObj.text) || "—";
      } else {
        els.liveNextWord.textContent = "مخفية";
      }
    }

    const hasBlockedError = (liveState.words || []).some(
      (w) => w.is_pointer && (w.status === "error" || w.status === "uncertain")
    );
    els.btnLiveHint.classList.toggle("hidden", liveState.completed || !liveState.can_hint);
    els.btnLiveSkip.classList.toggle("hidden", liveState.completed || !hasBlockedError);

    renderMushafWords(liveState);

    const hasHintAtPointer = (liveState.words || []).some(
      (w) => w.is_pointer && w.status === "hinted"
    );
    const hasRevealedTarget =
      liveState.recitation_started === true ||
      (liveState.pointer || 0) > 0 ||
      (liveState.words || []).some((w) => w.revealed);
    if (hasRevealedTarget && !state.liveRecitationStarted) {
      state.liveRecitationStarted = true;
      state.recordStartTs = Date.now();
    }
    if (liveState.completed) {
      els.liveHintLine.textContent = "أحسنت! وصلت إلى نهاية الآيات — اضغط «إيقاف» لعرض النتيجة.";
      els.liveHintLine.classList.remove("hidden");
    } else if (!hasRevealedTarget && liveState.waiting_for_start !== false) {
      els.liveHintLine.textContent = "بانتظار بدء التسميع…";
      els.liveHintLine.classList.remove("hidden");
    } else if (hasHintAtPointer) {
      els.liveHintLine.textContent = "تم كشف الكلمة التالية باللون الذهبي — اقرأها وأكمل التلاوة.";
      els.liveHintLine.classList.remove("hidden");
    } else {
      els.liveHintLine.classList.add("hidden");
    }
  }

  function exitLiveVisualMode() {
    els.readerBottomDock.classList.remove("is-live");
    els.dockLiveRow.classList.add("hidden");
    els.dockIdleRow.classList.remove("hidden");
    els.liveHintLine.classList.add("hidden");
    els.liveWordDetailBox.classList.add("hidden");
  }

  function applyLiveStateFromPayload(data, sid) {
    if (!data || !data.state) return;
    renderLiveState(data.state);
    const alerts = Array.isArray(data.state.alerts) ? data.state.alerts : [];
    if (alerts.length > 0) {
      for (const alert of alerts) {
        const key =
          (alert && alert.key) ||
          `alert:${alert && alert.word_index != null ? alert.word_index : sid}:${alert && alert.reason ? alert.reason : ""}`;
        const seenKey = `${sid}:${key}`;
        if (state.liveAlertSeenKeys.has(seenKey)) continue;
        state.liveAlertSeenKeys.add(seenKey);
        playLiveAlertSound(false);
      }
    } else if (data.state.should_alert) {
      // Backward-compatibility fallback for older payloads without alerts[]
      playLiveAlertSound(false);
    }
  }

  function enqueueLiveChunk(wavBlob, overlapSeconds = 0.0, endsMidSpeech = false) {
    if (!state.liveSessionId || !wavBlob || wavBlob.size <= 44) return;
    state.liveUploadQueue.push({ blob: wavBlob, overlapSeconds, endsMidSpeech });
    drainLiveQueue();
  }

  async function drainLiveQueue() {
    if (state.liveUploading) return;
    state.liveUploading = true;
    try {
      while (state.liveUploadQueue.length > 0 && state.liveSessionId) {
        const item = state.liveUploadQueue.shift();
        const sid = state.liveSessionId;
        try {
          const form = new FormData();
          form.append("audio", item.blob, "chunk.wav");
          form.append("overlap_seconds", String(item.overlapSeconds || 0));
          form.append("ends_mid_speech", item.endsMidSpeech ? "true" : "false");
          const res = await fetch(`/api/live/${encodeURIComponent(sid)}/chunk`, {
            method: "POST",
            body: form,
          });
          if (state.liveSessionId !== sid) break;
          if (!res.ok) {
            showLiveChunkWarning("تعذر تحليل مقطع صوتي — يستمر التسجيل بشكل طبيعي.");
            continue;
          }
          clearLiveChunkWarning();
          const data = await res.json();
          if (state.liveSessionId !== sid) break;
          applyLiveStateFromPayload(data, sid);
        } catch (_) {
          if (state.liveSessionId !== sid) break;
          showLiveChunkWarning("تعذر تحليل مقطع صوتي — يستمر التسجيل بشكل طبيعي.");
        }
      }
    } finally {
      state.liveUploading = false;
    }
  }

  function waitForLiveQueueIdle() {
    return new Promise((resolve) => {
      const check = () => {
        if (!state.liveUploading && state.liveUploadQueue.length === 0) resolve();
        else setTimeout(check, 80);
      };
      check();
    });
  }

  // ---------- Live Controls ----------
  els.btnLiveSoundToggle.addEventListener("click", async () => {
    const next = !(state.settings.live_alert_sound !== false);
    state.settings.live_alert_sound = next;
    if (next) unlockLiveAlertAudio();
    syncLiveSoundButton();
    if (els.settingLiveSound) els.settingLiveSound.checked = next;
    await fetch("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ live_alert_sound: next }),
    }).catch(() => {});
  });

  async function triggerHint() {
    if (state.liveSessionId) {
      els.btnLiveHint.disabled = true;
      try {
        const res = await fetch(`/api/live/${encodeURIComponent(state.liveSessionId)}/hint`, { method: "POST" });
        if (!res.ok) return;
        const data = await res.json();
        if (data.state) renderLiveState(data.state);
        if (data.hinted_word) {
          openWordDetailWithAudio(
            els.liveWordDetailBox,
            {
              status: "hinted",
              expected: data.hinted_word.text || data.hinted_word.expected,
              actual: null,
              surah: data.hinted_word.surah,
              ayah: data.hinted_word.ayah,
              confidence: null,
              diacritic_diffs: [],
            },
            false
          );
        }
      } finally {
        els.btnLiveHint.disabled = false;
      }
      return;
    }

    if (!state.isHiddenMode) setHiddenMode(true);
    const nextIdx = state.currentWords.findIndex(
      (_, idx) => !state.studyRevealedIndices.has(idx) && !state.studyHintedIndices.has(idx)
    );
    if (nextIdx >= 0) {
      state.studyHintedIndices.add(nextIdx);
      renderMushafWords(null);
    }
  }

  els.btnLiveHint.addEventListener("click", triggerHint);
  els.btnDockHint.addEventListener("click", triggerHint);

  els.btnLiveSkip.addEventListener("click", async () => {
    if (!state.liveSessionId) return;
    els.btnLiveSkip.disabled = true;
    try {
      const res = await fetch(`/api/live/${encodeURIComponent(state.liveSessionId)}/skip`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        if (data.state) renderLiveState(data.state);
      }
    } finally {
      els.btnLiveSkip.disabled = false;
    }
  });

  els.btnLiveStop.addEventListener("click", () => {
    if (state.isRecording) stopRecordingAndCheck();
  });

  els.btnLiveClose.addEventListener("click", async () => {
    if (state.isRecording) {
      state.isRecording = false;
      clearInterval(state.recordTimerHandle);
      try {
        state.processorNode?.disconnect();
        state.sourceNode?.disconnect();
        state.mediaStream?.getTracks().forEach((t) => t.stop());
        await state.audioCtx?.close();
      } catch (_) {}
    }
    const sid = state.liveSessionId;
    state.liveSessionId = null;
    state.liveUploadQueue = [];
    state.livePendingChunks = [];
    state.livePendingSamples = 0;
    state.liveOverlapTail = null;
    state.liveSilenceSamples = 0;
    state.liveChunkPeakRms = 0;
    clearLiveChunkWarning();
    if (sid) {
      fetch(`/api/live/${encodeURIComponent(sid)}`, { method: "DELETE" }).catch(() => {});
    }
    exitLiveVisualMode();
    renderMushafWords(null);
  });

  // ---------- Microphone Recording ----------
  function showMicError(msg) {
    els.micErrorBanner.textContent = msg;
    els.micErrorBanner.classList.remove("hidden");
  }

  function clearMicError() {
    els.micErrorBanner.classList.add("hidden");
    els.micErrorBanner.textContent = "";
  }

  async function startRecording() {
    if (!state.modelReady || state.isChecking) return;
    unlockLiveAlertAudio();
    clearMicError();
    clearLiveChunkWarning();
    stopListenPlayback();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showMicError("المتصفح لا يدعم التسجيل المباشر من الميكروفون. يمكنك اختيار ملف صوتي بدلاً من ذلك.");
      return;
    }

    if (state.liveMode) {
      try {
        const res = await fetch("/api/live/start", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            surah: state.currentSurah,
            start_ayah: state.startAyah,
            end_ayah: state.endAyah,
            mode: state.settings.mode,
            start_word_offset: state.drillActive ? state.drillWordOffset : 0,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          showMicError(data.detail || "تعذر بدء جلسة التسميع المباشر.");
          return;
        }
        state.liveSessionId = data.live_session_id;
        state.livePendingChunks = [];
        state.livePendingSamples = 0;
        state.liveOverlapTail = null;
        state.liveSilenceSamples = 0;
        state.liveChunkPeakRms = 0;
        state.liveUploadQueue = [];
        state.liveAlertSeenKeys = new Set();
        state.alertBeepNextAt = 0;
        setResultsViewActive(false);
        renderLiveState(data.state);
      } catch (_) {
        showMicError("تعذر الاتصال بالخادم المحلي.");
        return;
      }
    }

    try {
      let stream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            sampleRate: 16000,
            echoCancellation: false,
            noiseSuppression: false,
            autoGainControl: false,
          },
        });
      } catch (_) {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      }
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const audioCtx = new AudioCtx();
      const source = audioCtx.createMediaStreamSource(stream);
      const processor = audioCtx.createScriptProcessor(4096, 1, 1);

      // Warn if a low-bandwidth Bluetooth SCO/HFP headset mic is active
      const audioTrack = stream.getAudioTracks && stream.getAudioTracks()[0];
      const trackLabel = (audioTrack && audioTrack.label) || "";
      if (/bluetooth|hands-free|hfp|sco/i.test(trackLabel) && els.liveChunkWarning) {
        els.liveChunkWarning.textContent = "يُنصح باستخدام ميكروفون الجهاز بدل سماعة البلوتوث لدقة التسميع.";
        els.liveChunkWarning.classList.remove("hidden");
      }

      state.mediaStream = stream;
      state.audioCtx = audioCtx;
      state.sourceNode = source;
      state.processorNode = processor;
      state.inputSampleRate = audioCtx.sampleRate || 48000;
      state.recordedChunks = [];

      const SILENCE_RMS = 0.012;
      // Golden Tasmee Engine is natively streaming (100 ms chunks): stream continuous
      // 0.8 s chunks (including quiet pauses) so Golden's own adaptive voice gate and
      // pause detector never starve or trigger false stalls.
      const LIVE_CHUNK_SEC = 0.8;
      const rawGain = Number(state.settings && state.settings.mic_gain);
      let micGain = Number.isFinite(rawGain) ? Math.min(4.0, Math.max(0.5, rawGain)) : 1.0;

      processor.onaudioprocess = (ev) => {
        if (!state.isRecording) return;
        const input = ev.inputBuffer.getChannelData(0);
        const copy = new Float32Array(input.length);
        let clipped = 0;
        if (Math.abs(micGain - 1.0) > 0.01) {
          for (let i = 0; i < input.length; i++) {
            const v = input[i] * micGain;
            if (v >= 0.99 || v <= -0.99) clipped += 1;
            copy[i] = v > 1.0 ? 1.0 : v < -1.0 ? -1.0 : v;
          }
        } else {
          for (let i = 0; i < input.length; i++) {
            const v = input[i];
            if (v >= 0.99 || v <= -0.99) clipped += 1;
            copy[i] = v;
          }
        }
        if (clipped > input.length * 0.02 && micGain > 0.6) {
          micGain = Math.max(0.6, micGain * 0.85);
          console.warn("[tasmee3] mic clipping detected; backing off gain to", micGain.toFixed(2));
        }

        let sum = 0;
        for (let i = 0; i < copy.length; i++) sum += copy[i] * copy[i];
        const rms = Math.sqrt(sum / copy.length);

        if (state.liveMode && state.liveSessionId) {
          state.livePendingChunks.push(copy);
          state.livePendingSamples += copy.length;
          if (rms > state.liveChunkPeakRms) state.liveChunkPeakRms = rms;
          if (rms < SILENCE_RMS) state.liveSilenceSamples += copy.length;
          else state.liveSilenceSamples = 0;

          const chunkSec = state.livePendingSamples / state.inputSampleRate;
          const silenceSec = state.liveSilenceSamples / state.inputSampleRate;

          if (chunkSec >= LIVE_CHUNK_SEC) {
            const rawChunks = state.livePendingChunks;
            const trailingSilenceSec = silenceSec;
            state.livePendingChunks = [];
            state.livePendingSamples = 0;
            state.liveSilenceSamples = 0;
            state.liveChunkPeakRms = 0;

            const endsMidSpeech = trailingSilenceSec < 0.2;
            enqueueLiveChunk(
              encodeWav16kMono(rawChunks, state.inputSampleRate),
              0.0,
              endsMidSpeech
            );
          }
        } else {
          state.recordedChunks.push(copy);
        }
      };

      source.connect(processor);
      processor.connect(audioCtx.destination);

      state.isRecording = true;
      state.liveRecitationStarted = !state.liveMode;
      state.recordStartTs = state.liveMode ? null : Date.now();
      els.recordTimer.textContent = "00:00";
      els.recordTimerHandle = setInterval(() => {
        if (state.liveMode && !state.liveRecitationStarted) {
          els.recordTimer.textContent = "00:00";
          return;
        }
        const startedAt = state.recordStartTs || Date.now();
        const formatted = formatDuration((Date.now() - startedAt) / 1000);
        els.recordTimer.textContent = formatted;
        if (!state.liveMode && state.isRecording) {
          els.recordBtnLabel.textContent = `إيقاف ${formatted}`;
        }
      }, 250);

      if (!state.liveMode) {
        els.btnRecord.classList.add("is-recording");
        els.recordBtnLabel.textContent = "إيقاف 00:00";
      }
    } catch (err) {
      if (state.liveSessionId) {
        fetch(`/api/live/${encodeURIComponent(state.liveSessionId)}`, { method: "DELETE" }).catch(() => {});
        state.liveSessionId = null;
        exitLiveVisualMode();
      }
      if (err && (err.name === "NotAllowedError" || err.name === "PermissionDeniedError")) {
        showMicError("لم يُسمح بالوصول إلى الميكروفون. يرجى تفعيل إذن الميكروفون في المتصفح ثم المحاولة مجدداً.");
      } else if (err && err.name === "NotFoundError") {
        showMicError("لم يُعثر على ميكروفون متصل بهذا الجهاز. يمكنك اختيار ملف صوتي للفحص.");
      } else {
        showMicError("تعذر تشغيل الميكروفون. تأكد من عدم استخدامه في تطبيق آخر ثم حاول مجدداً.");
      }
    }
  }

  function flushOfflineTailOnStop() {
    const rate = state.inputSampleRate || 48000;
    const tailSec = state.livePendingSamples / rate;
    if (tailSec >= 0.3 && state.liveChunkPeakRms >= 0.015 && state.livePendingChunks.length > 0) {
      const prevTail = state.liveOverlapTail;
      const overlapSec = prevTail ? prevTail.length / rate : 0.0;
      const chunksToEncode = prevTail ? [prevTail, ...state.livePendingChunks] : state.livePendingChunks;
      enqueueLiveChunk(encodeWav16kMono(chunksToEncode, rate), overlapSec);
    }
    state.livePendingChunks = [];
    state.livePendingSamples = 0;
    state.liveOverlapTail = null;
    state.liveSilenceSamples = 0;
    state.liveChunkPeakRms = 0;
  }

  async function stopRecordingAndCheck() {
    if (!state.isRecording) return;
    state.isRecording = false;
    clearInterval(state.recordTimerHandle);
    els.btnRecord.classList.remove("is-recording");

    try {
      state.processorNode?.disconnect();
      state.sourceNode?.disconnect();
      state.mediaStream?.getTracks().forEach((t) => t.stop());
      await state.audioCtx?.close();
    } catch (_) {}

    if (state.liveMode && state.liveSessionId) {
      unlockLiveAlertAudio();
      state.isChecking = true;
      els.btnLiveStop.disabled = true;
      try {
        flushOfflineTailOnStop();
        await waitForLiveQueueIdle();

        const sid = state.liveSessionId;
        state.liveSessionId = null;
        const res = await fetch(`/api/live/${encodeURIComponent(sid)}/finish`, { method: "POST" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "تعذر إنهاء الجلسة.");

        clearLiveChunkWarning();
        exitLiveVisualMode();
        setHiddenMode(false);
        renderReport(data);
        const finishAlerts = Array.isArray(data.alerts) ? data.alerts : [];
        for (const alert of finishAlerts) {
          const key =
            (alert && alert.key) ||
            `alert:${alert && alert.word_index != null ? alert.word_index : sid}:${alert && alert.reason ? alert.reason : ""}`;
          const seenKey = `${sid}:${key}`;
          if (state.liveAlertSeenKeys.has(seenKey)) continue;
          state.liveAlertSeenKeys.add(seenKey);
          playLiveAlertSound(false);
        }
        refreshBackgroundHomeData();
      } catch (err) {
        clearLiveChunkWarning();
        showMicError(`حدث خطأ أثناء إنهاء الجلسة: ${err.message}`);
        exitLiveVisualMode();
      } finally {
        state.isChecking = false;
        els.btnLiveStop.disabled = false;
        els.btnRecord.disabled = !state.modelReady;
        els.recordBtnLabel.textContent = "سمّع";
      }
      return;
    }

    const wavBlob = encodeWav16kMono(state.recordedChunks, state.inputSampleRate);
    state.recordedChunks = [];
    await submitAudioForCheck(wavBlob, "recording.wav");
  }

  els.btnRecord.addEventListener("click", () => {
    unlockLiveAlertAudio();
    if (state.isRecording) stopRecordingAndCheck();
    else startRecording();
  });

  els.audioFileInput.addEventListener("change", async (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    els.audioFileInput.value = "";
    clearMicError();
    await submitAudioForCheck(file, file.name);
  });

  async function submitAudioForCheck(audioBlob, filename) {
    if (!state.modelReady) {
      showMicError("يرجى تحميل نموذج التلاوة أولاً.");
      return;
    }
    state.isChecking = true;
    els.btnRecord.disabled = true;
    els.recordBtnLabel.textContent = "يفحص...";
    try {
      const form = new FormData();
      form.append("audio", audioBlob, filename);
      form.append("surah", String(state.currentSurah));
      form.append("start_ayah", String(state.startAyah));
      form.append("end_ayah", String(state.endAyah));
      form.append("mode", state.settings.mode);
      if (state.drillActive && state.drillWordOffset > 0) {
        form.append("start_word_offset", String(state.drillWordOffset));
      }
      const res = await fetch("/api/check", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "تعذر فحص التلاوة.");

      setHiddenMode(false);
      renderReport(data);
      refreshBackgroundHomeData();
    } catch (err) {
      showMicError(`حدث خطأ أثناء الفحص: ${err.message}`);
    } finally {
      state.isChecking = false;
      els.btnRecord.disabled = !state.modelReady;
      els.recordBtnLabel.textContent = "سمّع";
    }
  }

  async function refreshBackgroundHomeData() {
    try {
      const [hRes, mRes] = await Promise.all([fetch("/api/history"), fetch("/api/mistakes")]);
      if (hRes.ok) state.recentHistory = (await hRes.json()).sessions || [];
      if (mRes.ok) state.mistakesData = await mRes.json();
      refreshHomeCards();
    } catch (_) {}
  }

  // ---------- Render Results (Same Flowing Mushaf Language) ----------
  function renderReport(data) {
    const rep = data.report;
    const c = rep.counts;
    stopListenPlayback();
    setResultsViewActive(true);
    els.wordDetailBox.classList.add("hidden");

    state.lastResultRange = { surah: rep.surah, start: rep.start_ayah, end: rep.end_ayah };

    const score = Number(rep.score || 0);
    els.scoreValue.textContent = score % 1 === 0 ? String(score) : score.toFixed(1);
    els.scoreValue.classList.remove("mid", "low");
    els.scoreBarFill.classList.remove("mid", "low");
    els.scoreBarFill.style.width = `${Math.max(0, Math.min(100, score))}%`;
    els.scoreBarAria.setAttribute("aria-valuenow", String(Math.round(score)));
    if (score < 70) {
      els.scoreValue.classList.add("low");
      els.scoreBarFill.classList.add("low");
    } else if (score < 90) {
      els.scoreValue.classList.add("mid");
      els.scoreBarFill.classList.add("mid");
    }

    const rangeLabel =
      rep.start_ayah === rep.end_ayah
        ? `سورة ${data.surah_name_ar} — الآية ${toArabicDigits(rep.start_ayah)}`
        : `سورة ${data.surah_name_ar} — الآيات ${toArabicDigits(rep.start_ayah)} إلى ${toArabicDigits(rep.end_ayah)}`;
    const modeNames = { light: "خفيف", normal: "عادي", strict: "صارم" };
    const dur = data.transcription?.duration_seconds ?? 0;
    els.resultsTitle.textContent = rangeLabel;
    els.resultsSubtitle.textContent = `المستوى ${modeNames[rep.mode] || "عادي"} • ${dur} ثانية • ${toArabicDigits(rep.total_expected_words)} كلمة`;
    els.privacyConfirmation.textContent = data.audio_deleted
      ? "تم حذف التسجيل الصوتي فور انتهاء الفحص."
      : "تم حفظ التسجيل الصوتي محلياً حسب إعداداتك.";

    const slip = rep.similar_verse_slip;
    if (slip && slip.expected && slip.matched) {
      els.similarSlipCard.classList.remove("hidden");
      els.slipNoticeText.textContent = slip.notice_ar || "";
      els.slipExpectedTitle.textContent = `الآية المطلوبة — ${slip.expected.label_ar}`;
      els.slipMatchedTitle.textContent = `الآية المتشابهة التي قرأتها — ${slip.matched.label_ar}`;
      els.slipExpectedWords.innerHTML = (slip.expected.words || [])
        .map((w) => (w.differs ? `<span class="slip-diff-word">${escapeHtml(w.text)}</span>` : `<span>${escapeHtml(w.text)}</span>`))
        .join(" ");
      els.slipMatchedWords.innerHTML = (slip.matched.words || [])
        .map((w) => (w.differs ? `<span class="slip-diff-word">${escapeHtml(w.text)}</span>` : `<span>${escapeHtml(w.text)}</span>`))
        .join(" ");
    } else {
      els.similarSlipCard.classList.add("hidden");
    }

    const hintedCount = c.hinted || 0;
    const clsFor = (base, val) => (val > 0 ? base : "strip-zero");
    els.statsGrid.innerHTML = `
      <div class="strip-item ${clsFor("strip-green", c.correct)}"><span class="strip-val">${c.correct}</span><span class="strip-lbl">صحيحة</span></div>
      <div class="strip-item ${clsFor("strip-red", c.missing)}"><span class="strip-val">${c.missing}</span><span class="strip-lbl">ناقصة</span></div>
      <div class="strip-item ${clsFor("strip-red", c.substituted)}"><span class="strip-val">${c.substituted}</span><span class="strip-lbl">مُبدَلة</span></div>
      <div class="strip-item ${clsFor("strip-red", c.extra)}"><span class="strip-val">${c.extra}</span><span class="strip-lbl">زائدة</span></div>
      ${hintedCount > 0 ? `<div class="strip-item strip-gold"><span class="strip-val">${hintedCount}</span><span class="strip-lbl">تلميح</span></div>` : ""}
      <div class="strip-item ${clsFor("strip-amber", c.uncertain)}"><span class="strip-val">${c.uncertain}</span><span class="strip-lbl">غير متأكد</span></div>
      <div class="strip-item ${clsFor("strip-amber", c.diacritic_possible)}"><span class="strip-val">${c.diacritic_possible}</span><span class="strip-lbl">تشكيل محتمل</span></div>
    `;

    // Same Continuous Flowing Mushaf Text with Inline Medallions (ZERO Boxes!)
    els.wordDiffFlow.innerHTML = "";
    const notes = [];
    const wordsList = rep.words || [];
    const lastIdxByAyah = {};
    wordsList.forEach((w, idx) => {
      if (w.expected && w.ayah != null) lastIdxByAyah[w.ayah] = idx;
    });

    const noteGroups = {
      errors: [],
      hints: [],
      review: [],
    };
    const seenNotes = new Set();
    const pushNote = (group, dot, text) => {
      const key = `${group}|${text}`;
      if (seenNotes.has(key)) return;
      seenNotes.add(key);
      noteGroups[group].push({ dot, text });
    };

    wordsList.forEach((w, idx) => {
      const span = document.createElement("span");
      span.setAttribute("role", "button");
      span.setAttribute("tabindex", "0");

      let cls = "mw ";
      let displayWord = w.expected || w.actual || "";
      const ayahSuffix = w.ayah ? ` (آية ${toArabicDigits(w.ayah)})` : "";

      if (w.status === "missing") {
        cls += "mw-missing";
        pushNote("errors", "red", `ناقصة: «${w.expected}»${ayahSuffix}`);
      } else if (w.status === "extra") {
        cls += "mw-extra";
        displayWord = w.actual || "";
        pushNote("errors", "red", `زائدة: «${w.actual}»${ayahSuffix}`);
      } else if (w.status === "substituted") {
        cls += "mw-error";
        pushNote(
          "errors",
          "red",
          `مُبدَلة: الصحيح «${w.expected}»، المسموع «${w.actual || "—"}»${ayahSuffix}`
        );
      } else if (w.status === "hinted") {
        cls += "mw-hinted";
        pushNote("hints", "gold", `تلميح: «${w.expected}»${ayahSuffix}`);
      } else if (w.status === "uncertain") {
        cls += "mw-amber";
        pushNote("review", "amber", `«${displayWord}» — مراجعة هادئة${ayahSuffix}`);
      } else if (w.status === "diacritic_possible") {
        cls += "mw-amber";
        if (w.note_ar) {
          pushNote("review", "amber", `«${w.expected}» — ${w.note_ar}`);
        } else {
          const diffDesc = (w.diacritic_diffs || [])
            .map((d) => `${d.letter}: ${d.expected_label_ar}`)
            .join("، ");
          pushNote("review", "amber", `«${w.expected}» — احتمال تشكيل (${diffDesc || "راجع التشكيل"})${ayahSuffix}`);
        }
      } else {
        cls += "mw-correct";
        if (w.self_corrected || w.note_ar === "صححتها بنفسك") {
          cls += " mw-self-corrected";
        }
      }

      span.className = cls;
      span.textContent = displayWord;
      bindWordActivation(span, () =>
        openWordDetailWithAudio(els.wordDetailBox, w, w.status !== "correct")
      );
      if (w.expected && w.ayah != null && lastIdxByAyah[w.ayah] === idx) {
        const pair = document.createElement("span");
        pair.className = "ayah-end-pair";
        pair.appendChild(span);
        pair.appendChild(document.createTextNode("\u00A0"));
        const medWrap = document.createElement("span");
        medWrap.innerHTML = ayahMedallionSvg(w.ayah).trim();
        pair.appendChild(medWrap.firstChild);
        els.wordDiffFlow.appendChild(pair);
        els.wordDiffFlow.appendChild(document.createTextNode(" "));
      } else {
        els.wordDiffFlow.appendChild(span);
        els.wordDiffFlow.appendChild(document.createTextNode(" "));
      }
    });

    const renderedSections = [
      { title: "تحتاج تصحيحاً", items: noteGroups.errors },
      { title: "مراجعة هادئة", items: noteGroups.review },
      { title: "تلميحات", items: noteGroups.hints },
    ].filter((sec) => sec.items.length > 0);

    if (renderedSections.length > 0) {
      els.notesPanel.classList.remove("hidden");
      els.notesList.innerHTML = renderedSections
        .map(
          (sec) =>
            `<li class="note-group-title">${escapeHtml(sec.title)} (${toArabicDigits(sec.items.length)})</li>` +
            sec.items
              .map(
                (n) =>
                  `<li class="note-row"><i class="note-dot note-dot-${n.dot}" aria-hidden="true"></i><span>${escapeHtml(n.text)}</span></li>`
              )
              .join("")
        )
        .join("");
    } else {
      els.notesPanel.classList.add("hidden");
    }

    els.rawTranscriptionText.textContent = rep.transcribed_text || "— (لم يُسمع كلام واضح)";
  }

  // ---------- Tap-a-Mistake Detail + On-Demand Single-Ayah Audio ----------
  async function loadInlineAyahAudio(surah, ayah, audioEl, statusEl, autoPlay) {
    if (!surah || !ayah) return;
    statusEl.textContent = `جارٍ تجهيز تلاوة الآية ${toArabicDigits(ayah)}...`;
    try {
      const res = await fetch(`/api/listen?surah=${surah}&ayah=${ayah}`);
      if (!res.ok) {
        let msg = "يتطلب الاستماع اتصالاً بالإنترنت لتحميل هذه الآية عند الطلب.";
        try { const j = await res.json(); if (j.detail) msg = j.detail; } catch (_) {}
        statusEl.textContent = msg;
        return;
      }
      setAudioObjectUrl(audioEl, await res.blob());
      audioEl.classList.remove("hidden");
      statusEl.textContent = `تلاوة الآية ${toArabicDigits(ayah)} الصحيحة (الشيخ الحصري)`;
      if (autoPlay) await audioEl.play().catch(() => {});
    } catch (_) {
      statusEl.textContent = "يتطلب الاستماع للآية اتصالاً بالإنترنت في المرة الأولى فقط.";
    }
  }

  function openWordDetailWithAudio(containerEl, w, autoPlay) {
    const labels = {
      correct: w.self_corrected ? "صححتها بنفسك" : "كلمة صحيحة",
      missing: "كلمة ناقصة لم تُقرأ",
      extra: "كلمة زائدة",
      substituted: "كلمة مُبدَلة",
      hinted: "تلميح",
      uncertain: "غير متأكد — استمع مجدداً",
      diacritic_possible: "احتمال خطأ في التشكيل",
    };
    const surahNum = w.surah || state.currentSurah;
    const ayahNum = w.ayah || state.startAyah;
    const confPct = w.confidence != null ? Math.round(Number(w.confidence) * 100) : 0;
    const confStr = confPct > 0 ? ` • الثقة: ${toArabicDigits(confPct)}%` : "";
    let extraInfo = "";
    if (w.status === "diacritic_possible" && w.note_ar) {
      extraInfo = ` — ${w.note_ar}`;
    } else if (w.diacritic_diffs && w.diacritic_diffs.length > 0) {
      extraInfo =
        " — " +
        w.diacritic_diffs
          .map((d) => `حرف «${d.letter}»: المتوقع ${d.expected_label_ar}، المسموع ${d.actual_label_ar}`)
          .join("؛ ");
    }
    if (w.note_ar && w.self_corrected) {
      extraInfo += ` — ${w.note_ar}`;
    }

    const isFlagged = w.status && w.status !== "correct" && w.status !== "hinted";
    const notMistakeBtnHtml = isFlagged
      ? `<button type="button" class="btn btn-ghost btn-sm btn-not-mistake">دي مش غلطة</button>`
      : "";

    containerEl.innerHTML = `
      <div class="word-detail-top">
        <div>
          <strong>${escapeHtml(labels[w.status] || w.status)}</strong>${confStr}
          • الصحيح: <span class="quran-inline">${escapeHtml(w.expected || "—")}</span>
          • المسموع: <span class="quran-inline">${escapeHtml(w.actual || "—")}</span>${escapeHtml(extraInfo)}
        </div>
        <div>
          ${notMistakeBtnHtml}
          <button type="button" class="btn btn-ghost btn-sm btn-play-word-ayah">استمع للآية ${toArabicDigits(ayahNum)}</button>
          <button type="button" class="icon-btn-xs btn-close-word-detail" aria-label="إغلاق">✕</button>
        </div>
      </div>
      <div class="word-detail-audio">
        <span class="setting-note word-audio-status"></span>
        <audio class="word-audio-el hidden" controls preload="none"></audio>
      </div>
    `;
    containerEl.classList.remove("hidden");

    const playBtn = containerEl.querySelector(".btn-play-word-ayah");
    const closeBtn = containerEl.querySelector(".btn-close-word-detail");
    const notMistakeBtn = containerEl.querySelector(".btn-not-mistake");
    const statusEl = containerEl.querySelector(".word-audio-status");
    const audioEl = containerEl.querySelector(".word-audio-el");

    if (notMistakeBtn) {
      notMistakeBtn.addEventListener("click", async () => {
        const prevStatus = w.status;
        w.status = "correct";
        w.color = "green";
        w.note_ar = "تم تأكيدها كصحيحة";
        if (state.lastReport && state.lastReport.counts) {
          const c = state.lastReport.counts;
          if (c[prevStatus] > 0) c[prevStatus] -= 1;
          c.correct = (c.correct || 0) + 1;
          const total = Math.max(1, (state.lastReport.word_diffs || []).filter((x) => x.expected).length);
          state.lastReport.score = Math.min(100, Math.round((c.correct / total) * 100));
          renderReport(state.lastReport);
        }
        containerEl.classList.add("hidden");
        try {
          await fetch("/api/false-alarms", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              surah: surahNum,
              ayah: ayahNum,
              expected_word: w.expected || "",
              heard_phonemes: w.actual || "",
              strictness_mode: state.settings.mode || "normal",
              alert_sensitivity: state.settings.alert_sensitivity || "calm",
              confidence: w.confidence != null ? Number(w.confidence) : null,
            }),
          });
        } catch (_) {}
      });
    }

    playBtn.addEventListener("click", () => {
      if (typeof playSheikhAyah === "function") {
        playSheikhAyah(surahNum, ayahNum, { continuous: false });
      } else {
        loadInlineAyahAudio(surahNum, ayahNum, audioEl, statusEl, true);
      }
    });
    closeBtn.addEventListener("click", () => {
      audioEl.pause();
      clearAudioObjectUrl(audioEl);
      containerEl.classList.add("hidden");
    });

    if (autoPlay && w.status !== "correct") {
      loadInlineAyahAudio(surahNum, ayahNum, audioEl, statusEl, true);
    }
  }

  // ---------- Retry & Listen ----------
  els.btnRetry.addEventListener("click", () => {
    stopListenPlayback();
    setResultsViewActive(false);
    els.wordDetailBox.classList.add("hidden");
    clearMicError();
    state.studyRevealedIndices.clear();
    state.studyHintedIndices.clear();
    setHiddenMode(state.settings.hide_text_default);
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  function stopListenPlayback() {
    state.listenQueue = [];
    state.listenIndex = 0;
    els.ayahAudioPlayer.pause();
    clearAudioObjectUrl(els.ayahAudioPlayer);
    els.listenBox.classList.add("hidden");
    els.listenError.classList.add("hidden");
  }

  async function playListenQueueIndex(idx) {
    if (idx >= state.listenQueue.length) {
      els.listenStatus.textContent = "انتهت التلاوة.";
      return;
    }
    state.listenIndex = idx;
    const item = state.listenQueue[idx];
    els.listenError.classList.add("hidden");
    els.listenStatus.textContent = `تلاوة الشيخ الحصري — الآية ${toArabicDigits(item.ayah)} (${idx + 1} من ${state.listenQueue.length})`;
    try {
      const check = await fetch(`/api/listen?surah=${item.surah}&ayah=${item.ayah}`);
      if (!check.ok) {
        let msg = "تعذر تحميل التلاوة الصحيحة.";
        try { const errJson = await check.json(); if (errJson.detail) msg = errJson.detail; } catch (_) {}
        els.listenError.textContent = msg;
        els.listenError.classList.remove("hidden");
        return;
      }
      setAudioObjectUrl(els.ayahAudioPlayer, await check.blob());
      await els.ayahAudioPlayer.play().catch(() => {});
    } catch (_) {
      els.listenError.textContent = "تعذر تشغيل التلاوة. تأكد من الاتصال بالإنترنت عند الاستماع لأول مرة.";
      els.listenError.classList.remove("hidden");
    }
  }

  els.ayahAudioPlayer.addEventListener("ended", () => {
    if (state.listenIndex + 1 < state.listenQueue.length) playListenQueueIndex(state.listenIndex + 1);
    else els.listenStatus.textContent = "انتهت التلاوة.";
  });

  els.btnListen.addEventListener("click", () => {
    const { surah, start, end } = state.lastResultRange;
    const queue = [];
    for (let a = start; a <= end; a++) queue.push({ surah, ayah: a });
    state.listenQueue = queue;
    els.listenBox.classList.remove("hidden");
    playListenQueueIndex(0);
  });

  els.btnStopListen.addEventListener("click", stopListenPlayback);

  // ---------- Settings ----------
  function setModeRadio(mode) {
    document.querySelectorAll('input[name="setting-mode"]').forEach((r) => {
      r.checked = r.value === mode;
    });
  }

  function getModeRadio() {
    const checked = document.querySelector('input[name="setting-mode"]:checked');
    return checked ? checked.value : "normal";
  }

  function applySettingsToUI(s) {
    state.settings = s;
    setModeRadio(s.mode);
    els.settingThreshold.value = String(s.confidence_threshold);
    els.thresholdDisplay.textContent = `${Math.round(s.confidence_threshold * 100)}%`;
    els.settingHideText.checked = Boolean(s.hide_text_default);
    els.settingSaveAudio.checked = Boolean(s.save_recordings);
    els.settingLiveSound.checked = s.live_alert_sound !== false;
    const legacyAdhkar = Boolean(s.adhkar_reminders_enabled);
    const morningOn = s.adhkar_morning_reminder_enabled !== undefined ? Boolean(s.adhkar_morning_reminder_enabled) : legacyAdhkar;
    const eveningOn = s.adhkar_evening_reminder_enabled !== undefined ? Boolean(s.adhkar_evening_reminder_enabled) : legacyAdhkar;
    els.settingAdhkarMorningReminder.checked = morningOn;
    els.settingAdhkarEveningReminder.checked = eveningOn;
    els.settingAdhkarMorningTime.value = s.adhkar_morning_time || "06:00";
    els.settingAdhkarEveningTime.value = s.adhkar_evening_time || "17:00";
    const sleepCb = $("setting-adhkar-sleep-reminder");
    const sleepTime = $("setting-adhkar-sleep-time");
    if (sleepCb) sleepCb.checked = Boolean(s.adhkar_sleep_reminder_enabled);
    if (sleepTime) sleepTime.value = s.adhkar_sleep_time || "22:30";
    const afterPrayerCb = $("setting-adhkar-after-prayer-reminder");
    const afterPrayerDelay = $("setting-adhkar-after-prayer-delay");
    if (afterPrayerCb) afterPrayerCb.checked = Boolean(s.adhkar_after_prayer_reminder_enabled);
    if (afterPrayerDelay) afterPrayerDelay.value = String(s.adhkar_after_prayer_delay_minutes ?? 15);
    els.settingQuranMode.value = s.quran_wird_mode === "khatmah" ? "khatmah" : "pages";
    els.settingQuranGoalPages.value = String(s.quran_daily_goal_pages || 5);
    els.settingQuranKhatmahDays.value = String(s.quran_khatmah_days || 30);
    els.settingQuranReminder.checked = Boolean(s.quran_reminder_enabled);
    els.settingQuranReminderTime.value = s.quran_reminder_time || "18:00";
    const fDelay = s.quran_followup_enabled === false ? 0 : (s.quran_followup_delay_hours ?? 3);
    if (els.settingQuranFollowupDelay) els.settingQuranFollowupDelay.value = String(fDelay);
    if (els.settingAlertSensitivity) els.settingAlertSensitivity.value = s.alert_sensitivity || "calm";
    if (els.settingReciter) els.settingReciter.value = s.reciter || "alafasy";
    if (els.sheikhReciterLabel) els.sheikhReciterLabel.textContent = reciterNameAr(s.reciter || "alafasy");
    if (els.settingFastingMonThuReminder) els.settingFastingMonThuReminder.checked = Boolean(s.fasting_mon_thu_enabled);
    if (els.settingFastingMonThuTime) els.settingFastingMonThuTime.value = s.fasting_mon_thu_time || "18:00";
    if (els.settingFridayKahfReminder) els.settingFridayKahfReminder.checked = Boolean(s.friday_kahf_enabled);
    if (els.settingFridayKahfTime) els.settingFridayKahfTime.value = s.friday_kahf_time || "09:00";
    if (els.settingFridaySalawatReminder) els.settingFridaySalawatReminder.checked = Boolean(s.friday_salawat_enabled);
    if (els.settingFridaySalawatTime) els.settingFridaySalawatTime.value = s.friday_salawat_time || "14:00";
    if (els.settingSalawatSchedule) els.settingSalawatSchedule.value = s.salawat_schedule === "daily" ? "daily" : "friday";
    const salawatCnt = Math.max(1, Math.min(100000, parseInt(s.salawat_target_count, 10) || 100));
    const salawatPresets = ["10", "50", "100", "500", "1000"];
    if (els.settingSalawatCountPreset) {
      els.settingSalawatCountPreset.value = salawatPresets.includes(String(salawatCnt)) ? String(salawatCnt) : "custom";
    }
    if (els.settingSalawatCustomCount) els.settingSalawatCustomCount.value = String(salawatCnt);
    if (els.salawatCustomCountWrap) {
      els.salawatCustomCountWrap.classList.toggle("hidden", salawatPresets.includes(String(salawatCnt)));
    }
    syncAdhkarReminderInputs();
    syncQuranSettingsInputs();
    syncQuranReminderInputs();
    syncLiveSoundButton();
    syncAllNotifications();
  }

  function syncAdhkarReminderInputs() {
    els.settingAdhkarMorningTime.disabled = !els.settingAdhkarMorningReminder.checked;
    els.settingAdhkarEveningTime.disabled = !els.settingAdhkarEveningReminder.checked;
  }

  function remindersEnabledInUI() {
    return Boolean(
      els.settingAdhkarMorningReminder.checked ||
      els.settingAdhkarEveningReminder.checked ||
      els.settingQuranReminder.checked
    );
  }

  function formatNotifTimestamp(ms) {
    const d = new Date(Number(ms) || 0);
    if (Number.isNaN(d.getTime())) return "—";
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function setNotifStatusText(msg, { adhkar = true, quran = false } = {}) {
    if (els.adhkarNotifStatus) {
      els.adhkarNotifStatus.textContent = msg || "";
      els.adhkarNotifStatus.classList.toggle("hidden", !msg || !adhkar);
    }
    if (els.quranNotifStatus) {
      els.quranNotifStatus.textContent = msg || "";
      els.quranNotifStatus.classList.toggle("hidden", !msg || !quran);
    }
  }

  function setHealthButtonsEnabled(enabled, reason = "") {
    [
      els.btnHealthFixNotifications,
      els.btnHealthFixExact,
      els.btnHealthFixBattery,
      els.btnHealthFixOem,
    ].forEach((btn) => {
      if (!btn) return;
      btn.disabled = !enabled;
      btn.title = enabled ? "" : reason;
      btn.setAttribute("aria-disabled", enabled ? "false" : "true");
    });
  }

  function refreshReminderHealth(st) {
    const native = window.TasmeeNativeNotifications;
    const setRow = (el, text, ok) => {
      if (!el) return;
      el.textContent = text;
      el.classList.toggle("is-ok", Boolean(ok));
      el.classList.toggle("is-warn", !ok);
    };
    if (!st || !native) {
      const reason = "متاح داخل تطبيق أندرويد فقط";
      setRow(els.healthNotificationsStatus, reason, false);
      setRow(els.healthExactStatus, reason, false);
      setRow(els.healthBatteryStatus, reason, false);
      setRow(els.healthOemStatus, reason, false);
      setHealthButtonsEnabled(false, reason);
      return;
    }
    setHealthButtonsEnabled(true);
    const notifOk =
      st.notifications === "granted" &&
      st.notificationsEnabled !== false &&
      st.channelEnabled !== false;
    const notifText = notifOk
      ? "الإشعارات مفعّلة ✓"
      : st.notifications === "prompt"
        ? "إذن الإشعارات لم يُطلب بعد"
        : "الإشعارات متوقفة — فعّلها ليصلك التذكير";
    setRow(els.healthNotificationsStatus, notifText, notifOk);
    setRow(
      els.healthExactStatus,
      st.exactAlarm ? "التوقيت الدقيق مسموح ✓ (يُستخدم setAlarmClock)" : "التوقيت الدقيق غير مسموح — قد تتأخر التذكيرات",
      Boolean(st.exactAlarm)
    );
    const batteryExempt = st.batteryExempt === true || st.batteryOptimized === false;
    setRow(
      els.healthBatteryStatus,
      batteryExempt ? "التطبيق مستثنى من تحسين البطارية ✓" : "تحسين البطارية مفعّل — قد يؤخّر أو يوقف التذكيرات",
      batteryExempt
    );
    const maker = st.manufacturer ? ` (${st.manufacturer})` : "";
    setRow(
      els.healthOemStatus,
      st.oemAggressive
        ? `نظام ${maker.trim() || "الشركة"} قد يقتل التطبيق في الخلفية — افتح إعدادات البدء التلقائي`
        : `لا يوجد تقييد معروف من الشركة المصنّعة${maker} ✓`,
      !st.oemAggressive
    );
    if (els.btnHealthFixOem) {
      els.btnHealthFixOem.classList.toggle("hidden", !st.oemAggressive);
    }
  }

  async function refreshNotifPermissionUI(showIfEnabled = false) {
    const anyOn = remindersEnabledInUI();
    const quranOn = Boolean(els.settingQuranReminder.checked);
    const nativeNotif = window.TasmeeNativeNotifications;
    if (nativeNotif) {
      try {
        const st = await nativeNotif.checkPermissions();
        const denied = st.notifications === "denied";
        const disabledInSystem = st.notificationsEnabled === false || st.channelEnabled === false;
        if (els.btnNotifExactAlarm) {
          els.btnNotifExactAlarm.classList.toggle("hidden", !anyOn || Boolean(st.exactAlarm));
        }
        if (els.btnNotifBattery) {
          els.btnNotifBattery.classList.toggle("hidden", !anyOn || !Boolean(st.batteryOptimized));
        }
        if (els.btnNotifSettings) {
          els.btnNotifSettings.classList.toggle("hidden", !(denied || disabledInSystem));
        }
        let msg = "";
        if (denied) {
          msg = "إذن الإشعارات غير مفعّل — افتح إعدادات إشعارات التطبيق وفعّل «السماح»، ثم عد للتطبيق ليُعاد الجدولة تلقائياً.";
        } else if (disabledInSystem) {
          msg = "إشعارات التطبيق متوقفة من إعدادات النظام — افتح إعدادات الإشعارات لتفعيلها.";
        } else if (st.notifications === "prompt") {
          msg = "سنطلب إذن الإشعارات لإرسال تذكيرات الأذكار والورد محلياً دون إنترنت.";
        } else if (!st.exactAlarm) {
          msg = "الإشعارات مفعّلة. للسماح بالتوقيت الدقيق على أندرويد ١٢+ اضغط «السماح بالتوقيت الدقيق».";
        } else if (st.batteryOptimized) {
          msg = "الإشعارات مفعّلة. قد يؤخر توفير البطارية التذكيرات؛ يمكنك استثناء التطبيق من تحسين البطارية.";
        } else {
          msg = "الإشعارات المحلية مفعّلة وتعمل دون إنترنت حتى بعد إعادة تشغيل الجهاز.";
        }
        setNotifStatusText(msg, {
          adhkar: anyOn || showIfEnabled || denied || disabledInSystem,
          quran: quranOn || showIfEnabled,
        });
        refreshReminderHealth(st);
        await refreshNotifDiagnostics();
        return st;
      } catch (_) {}
    }
    refreshReminderHealth(null);

    if (els.btnNotifExactAlarm) els.btnNotifExactAlarm.classList.add("hidden");
    if (els.btnNotifBattery) els.btnNotifBattery.classList.add("hidden");
    const browserDenied = "Notification" in window && Notification.permission === "denied";
    if (els.btnNotifSettings) els.btnNotifSettings.classList.add("hidden");
    if (anyOn || showIfEnabled || browserDenied) {
      setNotifStatusText(notifPermissionMessage(), {
        adhkar: anyOn || showIfEnabled || browserDenied,
        quran: quranOn || showIfEnabled,
      });
    } else {
      setNotifStatusText("", { adhkar: false, quran: false });
    }
    await refreshNotifDiagnostics();
    return null;
  }

  async function refreshNotifDiagnostics() {
    if (!els.notifDiagnostics) return;
    const lines = [];
    const nativeNotif = window.TasmeeNativeNotifications;
    let native = null;
    if (nativeNotif && typeof nativeNotif.getDiagnostics === "function") {
      try { native = await nativeNotif.getDiagnostics(); } catch (_) {}
    }
    if (native) {
      const permLabel = native.notifications === "granted"
        ? "مسموح"
        : native.notifications === "denied"
          ? "مرفوض — افتح إعدادات الإشعارات"
          : "سيُطلب عند التفعيل";
      lines.push(`إذن الإشعارات: ${permLabel}`);
      lines.push(`إشعارات التطبيق مفعّلة: ${native.notificationsEnabled === false ? "لا" : "نعم"}`);
      lines.push(`قناة التذكيرات: ${native.channelEnabled === false ? "متوقفة" : "مفعّلة"}`);
      lines.push(`التوقيت الدقيق: ${native.exactAlarm ? "مسموح ✓" : "غير مسموح — قد تتأخر التذكيرات"}`);
      lines.push(`تحسين البطارية: ${native.batteryOptimized ? "مفعّل — يُفضّل استثناء التطبيق" : "مستثنى ✓"}`);
      if (native.lastSyncAt) lines.push(`آخر مزامنة أصلية: ${formatNotifTimestamp(native.lastSyncAt)}`);
      let scheduled = [];
      try { scheduled = JSON.parse(native.scheduledJson || "[]"); } catch (_) { scheduled = []; }
      lines.push(`إجمالي المجدول أصلياً: ${scheduled.length}`);
      for (const item of scheduled) {
        const t = Number(item.triggerAtMs) || 0;
        if (t > 0) lines.push(`• ${item.title || item.key || "تذكير"} — ${formatNotifTimestamp(t)}${item.isFollowup ? " (متابعة)" : ""}`);
      }
    } else {
      const perm = "Notification" in window
        ? (Notification.permission === "granted" ? "مسموح" : Notification.permission === "denied" ? "مرفوض" : "سيُطلب")
        : "غير مدعومة";
      lines.push(`إشعارات المتصفح: ${perm}`);
      lines.push("التذكيرات في المتصفح تعمل أثناء فتح التطبيق فقط (أندرويد يستخدم الجدولة الأصلية).");
    }
    const computed = state.lastNotifReminders || [];
    lines.push(`المحسوب من الواجهة: ${computed.length} تذكير`);
    for (const r of computed) {
      lines.push(`• ${r.title} — ${formatNotifTimestamp(r.triggerAtMs)}${r.isFollowup ? " (متابعة)" : ""}`);
    }
    if (state.lastNotifSyncAt) {
      lines.push(`آخر مزامنة من الواجهة: ${formatNotifTimestamp(state.lastNotifSyncAt)}`);
    }
    els.notifDiagnostics.textContent = lines.join("\n");
  }

  async function requestNotifPermissionInContext() {
    const nativeNotif = window.TasmeeNativeNotifications;
    if (nativeNotif) {
      try {
        const st = await nativeNotif.checkPermissions();
        if (st.notifications !== "granted") {
          setNotifStatusText(
            "نحتاج إذن الإشعارات لتذكيرك بأذكارك ووردك اليومي محلياً دون إنترنت.",
            { adhkar: true, quran: true }
          );
          await nativeNotif.requestPermissions();
        }
      } catch (_) {}
      await refreshNotifPermissionUI(true);
      return;
    }
    if ("Notification" in window && Notification.permission === "default") {
      try {
        await Notification.requestPermission();
      } catch (_) {}
    }
    await refreshNotifPermissionUI(true);
  }

  function persistReminderSettings(patch, { delay = 0, key = "" } = {}) {
    state.settings = { ...(state.settings || {}), ...patch };
    const syncUi = () => {
      if (state.bootDone) syncAllNotifications();
      refreshNotifPermissionUI(true);
      refreshNotifDiagnostics();
    };
    const send = async () => {
      try {
        const res = await fetch("/api/settings", {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(patch),
        });
        if (!res.ok) return null;
        const data = await res.json();
        const merged = {};
        for (const k of Object.keys(patch)) {
          if (data && data[k] !== undefined) merged[k] = data[k];
        }
        state.settings = { ...(state.settings || {}), ...merged };
        syncUi();
        return data;
      } catch (_) {
        return null;
      }
    };
    const enqueue = () => {
      state.reminderSaveQueue = state.reminderSaveQueue.catch(() => {}).then(send);
      return state.reminderSaveQueue;
    };
    if (delay > 0) {
      if (key) {
        clearTimeout(state.reminderTimeDebounce[key]);
        state.reminderTimeDebounce[key] = setTimeout(enqueue, delay);
      } else {
        setTimeout(enqueue, delay);
      }
      return state.reminderSaveQueue;
    }
    if (key) clearTimeout(state.reminderTimeDebounce[key]);
    syncUi();
    return enqueue();
  }

  function bindReminderTimeInput(el, key, fallback) {
    if (!el) return;
    el.addEventListener("input", () => {
      persistReminderSettings({ [key]: el.value || fallback }, { delay: 350, key });
    });
    el.addEventListener("change", () => {
      persistReminderSettings({ [key]: el.value || fallback }, { key });
    });
  }

  [els.settingAdhkarMorningReminder, els.settingAdhkarEveningReminder].forEach((cb) => {
    cb.addEventListener("change", async () => {
      syncAdhkarReminderInputs();
      if (cb.checked) {
        await requestNotifPermissionInContext();
      }
      persistReminderSettings({
        adhkar_morning_reminder_enabled: Boolean(els.settingAdhkarMorningReminder.checked),
        adhkar_evening_reminder_enabled: Boolean(els.settingAdhkarEveningReminder.checked),
        adhkar_reminders_enabled: Boolean(
          els.settingAdhkarMorningReminder.checked || els.settingAdhkarEveningReminder.checked
        ),
      });
      await refreshNotifPermissionUI();
    });
  });

  bindReminderTimeInput(els.settingAdhkarMorningTime, "adhkar_morning_time", "06:00");
  bindReminderTimeInput(els.settingAdhkarEveningTime, "adhkar_evening_time", "17:00");
  bindReminderTimeInput($("setting-adhkar-sleep-time"), "adhkar_sleep_time", "22:30");

  [
    [$("setting-adhkar-sleep-reminder"), "adhkar_sleep_reminder_enabled"],
    [$("setting-adhkar-after-prayer-reminder"), "adhkar_after_prayer_reminder_enabled"],
    [els.settingFastingMonThuReminder, "fasting_mon_thu_enabled"],
    [els.settingFridayKahfReminder, "friday_kahf_enabled"],
    [els.settingFridaySalawatReminder, "friday_salawat_enabled"],
  ].forEach(([cb, key]) => {
    if (!cb) return;
    cb.addEventListener("change", async () => {
      if (cb.checked) {
        await requestNotifPermissionInContext();
      }
      persistReminderSettings({ [key]: Boolean(cb.checked) });
      await refreshNotifPermissionUI();
    });
  });

  const afterPrayerDelayEl = $("setting-adhkar-after-prayer-delay");
  if (afterPrayerDelayEl) {
    afterPrayerDelayEl.addEventListener("change", () => {
      const val = Math.max(0, Math.min(60, parseInt(afterPrayerDelayEl.value, 10) || 15));
      persistReminderSettings({ adhkar_after_prayer_delay_minutes: val });
    });
  }

  bindReminderTimeInput(els.settingFastingMonThuTime, "fasting_mon_thu_time", "18:00");
  bindReminderTimeInput(els.settingFridayKahfTime, "friday_kahf_time", "09:00");
  bindReminderTimeInput(els.settingFridaySalawatTime, "friday_salawat_time", "14:00");

  function getSelectedSalawatTargetCount() {
    const preset = els.settingSalawatCountPreset ? els.settingSalawatCountPreset.value : "100";
    if (preset !== "custom") return Math.max(1, parseInt(preset, 10) || 100);
    const custom = els.settingSalawatCustomCount ? parseInt(els.settingSalawatCustomCount.value, 10) : 100;
    return Math.max(1, Math.min(100000, Number.isFinite(custom) ? custom : 100));
  }

  if (els.settingSalawatSchedule) {
    els.settingSalawatSchedule.addEventListener("change", () => {
      persistReminderSettings({
        salawat_schedule: els.settingSalawatSchedule.value === "daily" ? "daily" : "friday",
      });
    });
  }
  if (els.settingSalawatCountPreset) {
    els.settingSalawatCountPreset.addEventListener("change", () => {
      const isCustom = els.settingSalawatCountPreset.value === "custom";
      if (els.salawatCustomCountWrap) els.salawatCustomCountWrap.classList.toggle("hidden", !isCustom);
      const cnt = getSelectedSalawatTargetCount();
      if (els.settingSalawatCustomCount && !isCustom) els.settingSalawatCustomCount.value = String(cnt);
      persistReminderSettings({ salawat_target_count: cnt });
    });
  }
  if (els.settingSalawatCustomCount) {
    els.settingSalawatCustomCount.addEventListener("change", () => {
      const cnt = getSelectedSalawatTargetCount();
      els.settingSalawatCustomCount.value = String(cnt);
      persistReminderSettings({ salawat_target_count: cnt });
    });
  }

  function notifPermissionMessage() {
    if (!("Notification" in window)) {
      return "هذا المتصفح لا يدعم الإشعارات المحلية.";
    }
    if (Notification.permission === "denied") {
      return "إذن الإشعارات محجوب في المتصفح؛ فعّله من إعدادات الموقع ليصلك التذكير.";
    }
    if (Notification.permission === "granted") {
      return "الإشعارات المحلية مفعّلة على هذا المتصفح (تعمل أثناء فتح التطبيق).";
    }
    return "عند التفعيل سيطلب المتصفح إذن الإشعارات المحلي لتذكيرك دون إنترنت.";
  }

  function syncQuranSettingsInputs() {
    const mode = els.settingQuranMode.value === "khatmah" ? "khatmah" : "pages";
    els.settingQuranGoalPagesWrap.classList.toggle("hidden", mode !== "pages");
    els.settingQuranKhatmahDaysWrap.classList.toggle("hidden", mode !== "khatmah");
  }

  function syncQuranReminderInputs() {
    const enabled = Boolean(els.settingQuranReminder.checked);
    els.quranReminderTimeRow.classList.toggle("is-disabled", !enabled);
    els.settingQuranReminderTime.disabled = !enabled;
    if (els.settingQuranFollowupDelay) els.settingQuranFollowupDelay.disabled = !enabled;
  }

  els.settingQuranMode.addEventListener("change", () => syncQuranSettingsInputs());
  els.settingQuranReminder.addEventListener("change", async () => {
    syncQuranReminderInputs();
    if (els.settingQuranReminder.checked) {
      await requestNotifPermissionInContext();
    }
    persistReminderSettings({ quran_reminder_enabled: Boolean(els.settingQuranReminder.checked) });
    await refreshNotifPermissionUI();
  });
  bindReminderTimeInput(els.settingQuranReminderTime, "quran_reminder_time", "18:00");
  if (els.settingQuranFollowupDelay) {
    els.settingQuranFollowupDelay.addEventListener("change", () => {
      const delayHours = parseInt(els.settingQuranFollowupDelay.value, 10) || 0;
      persistReminderSettings({
        quran_followup_enabled: delayHours > 0,
        quran_followup_delay_hours: delayHours,
      });
    });
  }

  if (els.btnNotifExactAlarm) {
    els.btnNotifExactAlarm.addEventListener("click", async () => {
      if (window.TasmeeNativeNotifications) {
        try { await window.TasmeeNativeNotifications.openExactAlarmSettings(); } catch (_) {}
      }
    });
  }

  if (els.btnNotifBattery) {
    els.btnNotifBattery.addEventListener("click", async () => {
      if (window.TasmeeNativeNotifications) {
        try {
          if (typeof window.TasmeeNativeNotifications.requestBatteryExemption === "function") {
            await window.TasmeeNativeNotifications.requestBatteryExemption();
          } else {
            await window.TasmeeNativeNotifications.openBatterySettings();
          }
        } catch (_) {}
      }
    });
  }

  if (els.btnNotifSettings) {
    els.btnNotifSettings.addEventListener("click", async () => {
      if (window.TasmeeNativeNotifications && typeof window.TasmeeNativeNotifications.openNotificationSettings === "function") {
        try { await window.TasmeeNativeNotifications.openNotificationSettings(); } catch (_) {}
      }
    });
  }

  if (els.btnNotifRefreshDiagnostics) {
    els.btnNotifRefreshDiagnostics.addEventListener("click", async () => {
      await refreshNotifPermissionUI(true);
      if (state.bootDone) syncAllNotifications();
      await refreshNotifDiagnostics();
    });
  }

  if (els.btnTestNotification) {
    els.btnTestNotification.addEventListener("click", async () => {
      await requestNotifPermissionInContext();
      const nativeNotif = window.TasmeeNativeNotifications;
      if (nativeNotif) {
        try {
          const res = await nativeNotif.sendTestNotification({
            title: "سمّع — اختبار الإشعار",
            body: "تذكيرات الأذكار والورد تعمل بنجاح دون إنترنت.",
            action: "quran_wird",
          });
          const sent = Boolean(res && res.sent);
          await refreshNotifPermissionUI(true);
          setNotifStatusText(
            sent
              ? "تم إرسال إشعار تجريبي — تحقّق من شريط الإشعارات."
              : "تعذّر إرسال الإشعار؛ تأكّد من تفعيل إذن الإشعارات في إعدادات الجهاز.",
            { adhkar: true, quran: Boolean(els.settingQuranReminder.checked) }
          );
          await refreshNotifDiagnostics();
          if (!sent && els.btnNotifSettings) els.btnNotifSettings.classList.remove("hidden");
        } catch (_) {}
        return;
      }
      if ("Notification" in window && Notification.permission === "granted") {
        try {
          const n = new Notification("سمّع — اختبار الإشعار", {
            body: "تذكيرات الأذكار والورد تعمل بنجاح دون إنترنت.",
            icon: "/static/brand/favicon-192.png",
            dir: "rtl",
            lang: "ar",
          });
          n.onclick = () => { window.focus(); handleNotificationAction("quran_wird"); n.close(); };
          setNotifStatusText("تم إرسال إشعار تجريبي بنجاح.", { adhkar: true, quran: Boolean(els.settingQuranReminder.checked) });
        } catch (_) {}
      } else {
        await refreshNotifPermissionUI(true);
      }
    });
  }

  if (els.btnHealthFixNotifications) {
    els.btnHealthFixNotifications.addEventListener("click", async () => {
      const nativeNotif = window.TasmeeNativeNotifications;
      if (!nativeNotif) return;
      try {
        const st = await nativeNotif.checkPermissions();
        if (st.notifications !== "granted") {
          await nativeNotif.requestPermissions();
        } else if (typeof nativeNotif.openNotificationSettings === "function") {
          await nativeNotif.openNotificationSettings();
        }
      } catch (_) {}
      await refreshNotifPermissionUI(true);
    });
  }

  if (els.btnHealthFixExact) {
    els.btnHealthFixExact.addEventListener("click", async () => {
      if (!window.TasmeeNativeNotifications) return;
      try { await window.TasmeeNativeNotifications.openExactAlarmSettings(); } catch (_) {}
      await refreshNotifPermissionUI(true);
    });
  }

  if (els.btnHealthFixBattery) {
    els.btnHealthFixBattery.addEventListener("click", async () => {
      const nativeNotif = window.TasmeeNativeNotifications;
      if (!nativeNotif) return;
      try {
        if (typeof nativeNotif.requestBatteryExemption === "function") {
          await nativeNotif.requestBatteryExemption();
        } else {
          await nativeNotif.openBatterySettings();
        }
      } catch (_) {}
      await refreshNotifPermissionUI(true);
    });
  }

  if (els.btnHealthFixOem) {
    els.btnHealthFixOem.addEventListener("click", async () => {
      const nativeNotif = window.TasmeeNativeNotifications;
      if (!nativeNotif) return;
      try {
        if (typeof nativeNotif.openOemSettings === "function") {
          await nativeNotif.openOemSettings();
        } else {
          await nativeNotif.openBatterySettings();
        }
      } catch (_) {}
      await refreshNotifPermissionUI(true);
    });
  }

  if (els.btnTestReminderMinute) {
    els.btnTestReminderMinute.addEventListener("click", async () => {
      if (els.testReminderStatus) {
        els.testReminderStatus.classList.remove("hidden");
        els.testReminderStatus.textContent = "جارٍ جدولة التذكير التجريبي بعد دقيقة…";
      }
      await requestNotifPermissionInContext();
      const nativeNotif = window.TasmeeNativeNotifications;
      if (nativeNotif && typeof nativeNotif.scheduleTestReminder === "function") {
        try {
          const res = await nativeNotif.scheduleTestReminder({
            delaySeconds: 60,
            title: "سمّع — تذكير تجريبي",
            body: "جرّب التذكير بعد دقيقة: اضغط هنا لفتح وردك القرآني.",
            action: "quran_wird",
          });
          if (els.testReminderStatus) {
            els.testReminderStatus.textContent = res && res.scheduled
              ? "تم جدولة تذكير تجريبي بعد دقيقة — يمكنك تصغير التطبيق والانتظار، والضغط على الإشعار يفتح وردك القرآني."
              : "تعذّر جدولة التذكير التجريبي — تحقّق من إذن الإشعارات.";
          }
          await refreshNotifPermissionUI(true);
          await refreshNotifDiagnostics();
          return;
        } catch (_) {}
      }
      if ("Notification" in window && Notification.permission === "granted") {
        if (els.testReminderStatus) {
          els.testReminderStatus.textContent = "تم جدولة تذكير تجريبي بعد دقيقة (يعمل أثناء فتح التطبيق).";
        }
        setTimeout(() => {
          try {
            new Notification("سمّع — تذكير تجريبي", {
              body: "جرّب التذكير بعد دقيقة: اضغط هنا لفتح وردك القرآني.",
              icon: "/static/brand/favicon-192.png",
              dir: "rtl",
              lang: "ar",
            });
          } catch (_) {}
        }, 60000);
      } else if (els.testReminderStatus) {
        els.testReminderStatus.textContent = "نحتاج إذن الإشعارات أولاً.";
      }
    });
  }

  els.settingThreshold.addEventListener("input", () => {
    els.thresholdDisplay.textContent = `${Math.round(parseFloat(els.settingThreshold.value) * 100)}%`;
  });

  els.btnTestSound.addEventListener("click", () => {
    unlockLiveAlertAudio();
    playLiveAlertSound(true);
  });

  if (els.btnCalibrateMic) {
    els.btnCalibrateMic.addEventListener("click", async () => {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        if (els.micCalibrationStatus) {
          els.micCalibrationStatus.textContent = "الميكروفون غير متاح في هذا المتصفح.";
          els.micCalibrationStatus.classList.remove("hidden");
        }
        return;
      }
      els.btnCalibrateMic.disabled = true;
      if (els.micCalibrationStatus) {
        els.micCalibrationStatus.textContent = "اقرأ أول سورة الفاتحة بصوتك المعتاد لمدة ١٠ ثوانٍ...";
        els.micCalibrationStatus.classList.remove("hidden");
      }
      let stream = null;
      let ctx = null;
      try {
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            audio: {
              channelCount: 1,
              sampleRate: 16000,
              echoCancellation: false,
              noiseSuppression: false,
              autoGainControl: false,
            },
          });
        } catch (_) {
          stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        }
        ctx = new (window.AudioContext || window.webkitAudioContext)();
        const src = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 2048;
        src.connect(analyser);
        const buf = new Float32Array(analyser.fftSize);
        const rmsSamples = [];
        let maxPeak = 0.0001;
        const startTs = Date.now();
        await new Promise((resolve) => {
          const timer = setInterval(() => {
            analyser.getFloatTimeDomainData(buf);
            let sumSq = 0;
            for (let i = 0; i < buf.length; i++) {
              const v = Math.abs(buf[i]);
              sumSq += buf[i] * buf[i];
              if (v > maxPeak) maxPeak = v;
            }
            const rms = Math.sqrt(sumSq / buf.length);
            rmsSamples.push(rms);
            const elapsed = Math.floor((Date.now() - startTs) / 1000);
            if (els.micCalibrationStatus) {
              els.micCalibrationStatus.textContent = `جارٍ المعايرة (${toArabicDigits(Math.min(10, elapsed))} / ١٠ ثوانٍ) — اقرأ الفاتحة...`;
            }
            if (Date.now() - startTs >= 10000) {
              clearInterval(timer);
              resolve();
            }
          }, 150);
        });
        rmsSamples.sort((a, b) => a - b);
        const noiseRms = Math.max(1e-5, rmsSamples[Math.floor(rmsSamples.length * 0.15)] || 1e-4);
        const speechRms = Math.max(1e-5, rmsSamples[Math.floor(rmsSamples.length * 0.8)] || 1e-3);
        const rmsDb = Math.max(-90, Math.min(0, 20 * Math.log10(speechRms)));
        const noiseDb = Math.max(-90, Math.min(0, 20 * Math.log10(noiseRms)));
        const peakDb = Math.max(-90, Math.min(0, 20 * Math.log10(maxPeak)));
        const res = await fetch("/api/calibrate-mic", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ rms_db: rmsDb, noise_floor_db: noiseDb, peak_db: peakDb }),
        });
        if (res.ok) {
          const data = await res.json();
          state.settings.mic_gain = data.mic_gain;
          state.settings.mic_calibrated = true;
          if (els.micCalibrationStatus) {
            els.micCalibrationStatus.textContent = `${data.guidance_ar} (الكسب: ${data.mic_gain}x)`;
          }
        }
      } catch (_) {
        if (els.micCalibrationStatus) {
          els.micCalibrationStatus.textContent = "تعذّر الوصول إلى الميكروفون للمعايرة.";
        }
      } finally {
        if (stream) stream.getTracks().forEach((t) => t.stop());
        if (ctx) ctx.close().catch(() => {});
        els.btnCalibrateMic.disabled = false;
      }
    });
  }

  if (els.btnExportFalseAlarms) {
    els.btnExportFalseAlarms.addEventListener("click", async () => {
      try {
        const res = await fetch("/api/false-alarms");
        if (!res.ok) return;
        const data = await res.json();
        const text = JSON.stringify(data, null, 2);
        const blob = new Blob([text], { type: "application/json" });
        const file = new File([blob], "tasmee3-false-alarms.json", { type: "application/json" });
        if (navigator.share && navigator.canShare && navigator.canShare({ files: [file] })) {
          await navigator.share({ title: "تقارير سمّع — دي مش غلطة", files: [file] });
        } else {
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "tasmee3-false-alarms.json";
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        }
        if (els.micCalibrationStatus) {
          const n = (data.reports || []).length;
          els.micCalibrationStatus.textContent = `تم تصدير ${toArabicDigits(n)} تقريراً محلياً (بدون أي صوت).`;
          els.micCalibrationStatus.classList.remove("hidden");
        }
      } catch (_) {}
    });
  }

  function formatBytesAr(bytes) {
    const n = Math.max(0, Number(bytes) || 0);
    if (n < 1024) return `${toArabicDigits(n)} بايت`;
    if (n < 1024 * 1024) return `${toArabicDigits((n / 1024).toFixed(1))} ك.ب`;
    return `${toArabicDigits((n / (1024 * 1024)).toFixed(2))} م.ب`;
  }

  function renderPrivacyStorage(data) {
    if (!els.privacyStorageSize) return;
    const counts = data && data.counts ? data.counts : {};
    els.privacyStorageSize.textContent = formatBytesAr(data && data.total_bytes);
    if (els.privacyStorageCounts) {
      els.privacyStorageCounts.textContent =
        `الجلسات: ${toArabicDigits(counts.sessions || 0)} • الأخطاء: ${toArabicDigits(counts.mistakes || 0)}` +
        ` • التسجيلات: ${toArabicDigits(data.recordings_count || 0)}` +
        ` • التقارير: ${toArabicDigits(counts.false_alarm_reports || 0)}` +
        ` • المحفوظات: ${toArabicDigits((counts.quran_favorites || 0) + (counts.quran_notes || 0))}`;
    }
  }

  async function loadPrivacyStorage() {
    if (!els.privacyStorageSize) return;
    try {
      const res = await queueLocalApi(() => fetch("/api/privacy/storage"));
      if (!res.ok) return;
      renderPrivacyStorage(await res.json());
    } catch (_) {
      els.privacyStorageSize.textContent = "تعذّر حساب الحجم";
    }
  }

  // Every Python-dependent local action is queued so rapid taps never interleave
  // or become silent dead clicks while the engine is busy.
  function queueLocalApi(task) {
    if (window.tasmee3UiQueue && typeof window.tasmee3UiQueue.enqueue === "function") {
      return window.tasmee3UiQueue.enqueue(task);
    }
    state.privacyActionQueue = (state.privacyActionQueue || Promise.resolve())
      .then(task, task)
      .catch((err) => {
        showTransientToast("تعذّر تنفيذ العملية — حاول مجدداً");
        throw err;
      });
    return state.privacyActionQueue;
  }

  function showTransientToast(text) {
    let toast = $("tasmee3-ui-toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "tasmee3-ui-toast";
      toast.setAttribute("role", "status");
      toast.style.cssText =
        "position:fixed;bottom:86px;left:50%;transform:translateX(-50%);z-index:9999;" +
        "background:var(--surface);color:var(--text);border:1px solid var(--border-strong);" +
        "border-radius:999px;padding:8px 16px;font-size:0.84rem;box-shadow:var(--shadow-float);";
      document.body.appendChild(toast);
    }
    toast.textContent = text;
    toast.classList.remove("hidden");
    clearTimeout(showTransientToast._t);
    showTransientToast._t = setTimeout(() => toast.classList.add("hidden"), 2600);
  }

  if (els.btnPrivacyRefresh) {
    els.btnPrivacyRefresh.addEventListener("click", () => loadPrivacyStorage());
  }
  if (els.btnPrivacyWipe) {
    els.btnPrivacyWipe.addEventListener("click", () => {
      if (els.privacyConfirmBox) els.privacyConfirmBox.classList.remove("hidden");
      if (els.btnPrivacyWipeConfirm) els.btnPrivacyWipeConfirm.focus();
    });
  }
  if (els.btnPrivacyWipeCancel) {
    els.btnPrivacyWipeCancel.addEventListener("click", () => {
      if (els.privacyConfirmBox) els.privacyConfirmBox.classList.add("hidden");
    });
  }
  if (els.btnPrivacyWipeConfirm) {
    els.btnPrivacyWipeConfirm.addEventListener("click", async () => {
      els.btnPrivacyWipeConfirm.disabled = true;
      els.btnPrivacyWipeConfirm.textContent = "جارٍ المسح…";
      try {
        const res = await queueLocalApi(() => fetch("/api/privacy/wipe", { method: "POST" }));
        if (!res.ok) throw new Error("wipe failed");
        const data = await res.json();
        renderPrivacyStorage(data.usage || {});
        if (els.privacyConfirmBox) els.privacyConfirmBox.classList.add("hidden");
        if (els.privacyWipeStatus) {
          els.privacyWipeStatus.textContent = `تم مسح كل بياناتك نهائياً (تحرير ${formatBytesAr(data.freed_bytes)}). إعداداتك محفوظة.`;
          els.privacyWipeStatus.classList.remove("hidden");
        }
        state.recentHistory = [];
        state.mistakesData = { mistakes: [], total: 0 };
        state.quranSaved = { favorites: [], notes: [] };
        if (typeof refreshHomeCards === "function") refreshHomeCards();
        if (typeof renderHistoryList === "function") renderHistoryList([]);
        if (typeof renderMistakesList === "function") renderMistakesList();
      } catch (_) {
        if (els.privacyWipeStatus) {
          els.privacyWipeStatus.textContent = "تعذّر مسح البيانات — حاول مجدداً.";
          els.privacyWipeStatus.classList.remove("hidden");
        }
      } finally {
        els.btnPrivacyWipeConfirm.disabled = false;
        els.btnPrivacyWipeConfirm.textContent = "تأكيد المسح النهائي";
      }
    });
  }

  els.btnSaveSettings.addEventListener("click", async () => {
    const morningOn = Boolean(els.settingAdhkarMorningReminder.checked);
    const eveningOn = Boolean(els.settingAdhkarEveningReminder.checked);
    const quranReminderOn = Boolean(els.settingQuranReminder.checked);
    const followupDelay = els.settingQuranFollowupDelay
      ? parseInt(els.settingQuranFollowupDelay.value, 10) || 0
      : 3;
    if (morningOn || eveningOn || quranReminderOn) {
      await requestNotifPermissionInContext();
    }
    const payload = {
      mode: getModeRadio(),
      alert_sensitivity: els.settingAlertSensitivity ? els.settingAlertSensitivity.value : "calm",
      reciter: els.settingReciter ? els.settingReciter.value : "alafasy",
      confidence_threshold: parseFloat(els.settingThreshold.value),
      hide_text_default: els.settingHideText.checked,
      save_recordings: els.settingSaveAudio.checked,
      live_alert_sound: els.settingLiveSound.checked,
      adhkar_reminders_enabled: morningOn || eveningOn,
      adhkar_morning_reminder_enabled: morningOn,
      adhkar_evening_reminder_enabled: eveningOn,
      adhkar_morning_time: els.settingAdhkarMorningTime.value || "06:00",
      adhkar_evening_time: els.settingAdhkarEveningTime.value || "17:00",
      adhkar_sleep_reminder_enabled: Boolean($("setting-adhkar-sleep-reminder") && $("setting-adhkar-sleep-reminder").checked),
      adhkar_sleep_time: ($("setting-adhkar-sleep-time") && $("setting-adhkar-sleep-time").value) || "22:30",
      adhkar_after_prayer_reminder_enabled: Boolean($("setting-adhkar-after-prayer-reminder") && $("setting-adhkar-after-prayer-reminder").checked),
      adhkar_after_prayer_delay_minutes: Math.max(0, Math.min(60, parseInt($("setting-adhkar-after-prayer-delay") && $("setting-adhkar-after-prayer-delay").value, 10) || 15)),
      quran_wird_mode: els.settingQuranMode.value || "pages",
      quran_daily_goal_pages: Math.max(1, parseInt(els.settingQuranGoalPages.value, 10) || 5),
      quran_khatmah_days: parseInt(els.settingQuranKhatmahDays.value, 10) || 30,
      quran_reminder_enabled: quranReminderOn,
      quran_reminder_time: els.settingQuranReminderTime.value || "18:00",
      quran_followup_enabled: followupDelay > 0,
      quran_followup_delay_hours: followupDelay,
      fasting_mon_thu_enabled: Boolean(els.settingFastingMonThuReminder && els.settingFastingMonThuReminder.checked),
      fasting_mon_thu_time: (els.settingFastingMonThuTime && els.settingFastingMonThuTime.value) || "18:00",
      friday_kahf_enabled: Boolean(els.settingFridayKahfReminder && els.settingFridayKahfReminder.checked),
      friday_kahf_time: (els.settingFridayKahfTime && els.settingFridayKahfTime.value) || "09:00",
      friday_salawat_enabled: Boolean(els.settingFridaySalawatReminder && els.settingFridaySalawatReminder.checked),
      friday_salawat_time: (els.settingFridaySalawatTime && els.settingFridaySalawatTime.value) || "14:00",
      salawat_schedule: (els.settingSalawatSchedule && els.settingSalawatSchedule.value === "daily") ? "daily" : "friday",
      salawat_target_count: getSelectedSalawatTargetCount(),
    };
    const res = await fetch("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      applySettingsToUI(await res.json());
      await refreshNotifPermissionUI();
      if (state.quranWird) await loadQuranWird();
      els.settingsSavedMsg.classList.remove("hidden");
      setTimeout(() => els.settingsSavedMsg.classList.add("hidden"), 2500);
    } else {
      let msg = "تعذّر حفظ الإعدادات.";
      try {
        const err = await res.json();
        if (err && err.detail) msg = String(err.detail);
      } catch (_) {}
      showTransientToast(msg);
    }
  });

  // =========================================================================
  // ADHKAR («الأذكار») — Categories, Calm Counter, Local Resume, Wird & Streak
  // =========================================================================
  const DHIKR_RING_CIRCUMFERENCE = 2 * Math.PI * 56; // 351.858...

  const ADHKAR_ICONS = {
    sun: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
    moon: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
    stars: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z"/><path d="M19 3v4M17 5h4"/></svg>',
    sunrise: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M17 18a5 5 0 0 0-10 0"/><line x1="12" y1="9" x2="12" y2="2"/><line x1="4.22" y1="10.22" x2="5.64" y2="11.64"/><line x1="1" y1="18" x2="3" y2="18"/><line x1="21" y1="18" x2="23" y2="18"/><line x1="18.36" y1="11.64" x2="19.78" y2="10.22"/><line x1="23" y1="22" x2="1" y2="22"/></svg>',
    prayer: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3c2.5 2.5 5 5.2 5 9a5 5 0 0 1-10 0c0-3.8 2.5-6.5 5-9z"/><path d="M5 21h14"/></svg>',
    door: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/></svg>',
    compass: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
    cup: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M17 8h1a4 4 0 0 1 0 8h-1"/><path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V8z"/><line x1="6" y1="2" x2="6" y2="4"/><line x1="10" y1="2" x2="10" y2="4"/><line x1="14" y1="2" x2="14" y2="4"/></svg>',
    droplet: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
    heart: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>',
    shield: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>',
    sparkles: '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 14.8 9.2 22 12 14.8 14.8 12 22 9.2 14.8 2 12 9.2 9.2 12 2"/></svg>',
  };

  function localDayStr(d = new Date()) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function formatStreakAr(days) {
    const n = Number(days) || 0;
    if (n === 0) return "٠ أيام";
    if (n === 1) return "يوم واحد";
    if (n === 2) return "يومان";
    if (n >= 3 && n <= 10) return `${toArabicDigits(n)} أيام`;
    return `${toArabicDigits(n)} يوماً`;
  }

  function formatRepeatAr(count) {
    const n = Number(count) || 1;
    if (n === 1) return "مرة واحدة";
    if (n === 2) return "مرتان";
    if (n >= 3 && n <= 10) return `${toArabicDigits(n)} مرات`;
    return `${toArabicDigits(n)} مرة`;
  }

  function formatDhikrCountAr(count) {
    const n = Number(count) || 0;
    if (n === 1) return "ذكر واحد";
    if (n === 2) return "ذكران";
    if (n >= 3 && n <= 10) return `${toArabicDigits(n)} أذكار`;
    return `${toArabicDigits(n)} ذكراً`;
  }

  function setAdhkarSubView(sub) {
    if (state.adhkarAutoAdvanceTimer) {
      clearTimeout(state.adhkarAutoAdvanceTimer);
      state.adhkarAutoAdvanceTimer = null;
    }
    state.adhkarSubView = sub;
    els.adhkarCategoriesPanel.classList.toggle("hidden", sub !== "categories");
    els.adhkarReaderPanel.classList.toggle("hidden", sub !== "reader");
    els.adhkarCompletePanel.classList.toggle("hidden", sub !== "complete");

    if (sub === "categories") {
      els.adhkarTopbarTitle.textContent = "الأذكار";
      els.adhkarBackLabel.textContent = "الرئيسية";
    } else if (state.adhkarActiveCategory) {
      els.adhkarTopbarTitle.textContent = state.adhkarActiveCategory.title_ar;
      els.adhkarBackLabel.textContent = "الفئات";
    }
  }

  els.btnAdhkarBack.addEventListener("click", () => {
    if (state.adhkarSubView !== "categories") {
      setAdhkarSubView("categories");
      ensureAdhkarCategoriesForView();
    } else {
      showView("home", { pushPrev: false });
    }
  });

  function refreshHomeWirdCard() {
    const wird = state.adhkarWird || {};
    const cats = state.adhkarCategories || [];
    const morningCat = cats.find((c) => c.id === "morning");
    const eveningCat = cats.find((c) => c.id === "evening");
    const hour = new Date().getHours();
    const isMorningTime = hour >= 3 && hour < 15;

    const streak = Number(wird.streak_days) || 0;
    els.homeWirdStreakText.textContent = `سلسلة الالتزام: ${formatStreakAr(streak)}`;

    const morningDone = Boolean(wird.morning_done);
    const eveningDone = Boolean(wird.evening_done);

    if (morningDone && eveningDone) {
      els.homeWirdTitle.textContent = "أتممت ورد الصباح والمساء اليوم ✓";
    } else if (isMorningTime && !morningDone) {
      els.homeWirdTitle.textContent = "حان وقت أذكار الصباح";
    } else if (!isMorningTime && !eveningDone) {
      els.homeWirdTitle.textContent = "حان وقت أذكار المساء";
    } else {
      els.homeWirdTitle.textContent = "أذكار اليوم";
    }

    const updateSlot = (btnEl, badgeEl, done, catInfo, activeWindow) => {
      btnEl.classList.toggle("is-done", done);
      btnEl.classList.toggle("is-active-window", !done && activeWindow);
      if (done) {
        badgeEl.textContent = "مكتملة ✓";
      } else if (catInfo && catInfo.in_progress) {
        badgeEl.textContent = `قيد القراءة • ${toArabicDigits(catInfo.done_items)} / ${toArabicDigits(catInfo.item_count)}`;
      } else if (activeWindow) {
        badgeEl.textContent = "وقتها الآن — ابدأ";
      } else {
        badgeEl.textContent = "لم تبدأ بعد";
      }
    };

    updateSlot(els.btnWirdMorning, els.wirdMorningBadge, morningDone, morningCat, isMorningTime);
    updateSlot(els.btnWirdEvening, els.wirdEveningBadge, eveningDone, eveningCat, !isMorningTime);
  }

  function renderAdhkarCategoriesGrid() {
    const wird = state.adhkarWird || {};
    const streak = Number(wird.streak_days) || 0;
    els.adhkarStreakText.textContent = `سلسلة الالتزام: ${formatStreakAr(streak)}`;

    const mState = wird.morning_done ? "الصباح ✓" : "الصباح";
    const eState = wird.evening_done ? "المساء ✓" : "المساء";
    els.adhkarTodayDoneText.textContent = `ورد اليوم: ${mState} • ${eState}`;

    els.adhkarGrid.innerHTML = "";
    state.adhkarCategories.forEach((cat) => {
      const pct = cat.item_count > 0 ? Math.round((cat.done_items / cat.item_count) * 100) : 0;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `adhkar-cat-card${cat.completed ? " is-completed" : ""}${cat.is_daily_wird ? " is-daily" : ""}`;
      btn.setAttribute("role", "listitem");
      btn.dataset.catId = cat.id;

      let badgeHtml = `<span class="adhkar-cat-badge">${formatDhikrCountAr(cat.item_count)}</span>`;
      if (cat.completed) {
        badgeHtml = `<span class="adhkar-cat-badge is-done">مكتملة ✓</span>`;
      } else if (cat.in_progress) {
        badgeHtml = `<span class="adhkar-cat-badge is-progress">${toArabicDigits(cat.done_items)} / ${toArabicDigits(cat.item_count)}</span>`;
      }

      btn.innerHTML = `
        <div class="adhkar-cat-head">
          <span class="adhkar-cat-icon" aria-hidden="true">${ADHKAR_ICONS[cat.icon] || ADHKAR_ICONS.sparkles}</span>
          ${badgeHtml}
        </div>
        <h3 class="adhkar-cat-title">${escapeHtml(cat.title_ar)}</h3>
        <p class="adhkar-cat-sub">${escapeHtml(cat.subtitle_ar)}</p>
        <div class="adhkar-cat-foot">
          <span>${formatDhikrCountAr(cat.item_count)}</span>
          <span>${cat.completed ? "إعادة أو مراجعة" : cat.in_progress ? "تابع من حيث توقفت" : "ابدأ الآن"}</span>
        </div>
        <div class="adhkar-cat-bar"><div class="adhkar-cat-bar-fill" style="width:${cat.completed ? 100 : pct}%"></div></div>
      `;
      btn.addEventListener("click", () => openAdhkarCategory(cat.id));
      els.adhkarGrid.appendChild(btn);
    });
    state.adhkarGridRendered = true;
  }

  function applyAdhkarCategories(payload, { renderGrid = state.currentView === "adhkar" } = {}) {
    if (!payload) return;
    state.adhkarCategories = payload.categories || [];
    state.adhkarWird = payload.wird || state.adhkarWird;
    state.adhkarLoadedDay = payload.day_date || state.adhkarLoadedDay || "";
    state.adhkarGridRendered = false;
    if (renderGrid) renderAdhkarCategoriesGrid();
    refreshHomeWirdCard();
    syncAllNotifications();
  }

  function renderAdhkarCategories(payload) {
    applyAdhkarCategories(payload, { renderGrid: true });
  }

  function ensureAdhkarCategoriesForView() {
    if (!state.adhkarCategories.length) return loadAdhkarCategories();
    if (!state.adhkarGridRendered) renderAdhkarCategoriesGrid();
    if (state.adhkarLoadedDay !== localDayStr()) return loadAdhkarCategories();
    return Promise.resolve();
  }

  async function loadAdhkarCategories({ force = false } = {}) {
    const day = localDayStr();
    if (!force && state.adhkarLoadedDay === day && state.adhkarCategories.length) {
      if (state.currentView === "adhkar" && !state.adhkarGridRendered) renderAdhkarCategoriesGrid();
      return;
    }
    if (state.adhkarCategoriesPromise) return state.adhkarCategoriesPromise;
    const request = (async () => {
      try {
        const res = await fetch(`/api/adhkar/categories?day=${encodeURIComponent(day)}`);
        if (res.ok) {
          applyAdhkarCategories(await res.json(), { renderGrid: state.currentView === "adhkar" });
        }
      } catch (_) {
      } finally {
        state.adhkarCategoriesPromise = null;
      }
    })();
    state.adhkarCategoriesPromise = request;
    return request;
  }

  function adhkarDetailKey(categoryId, day = localDayStr()) {
    return `${day}:${categoryId}`;
  }

  function prefetchAdhkarCategory(categoryId, day = localDayStr()) {
    if (!categoryId) return Promise.resolve(null);
    const key = adhkarDetailKey(categoryId, day);
    if (state.adhkarDetailCache.has(key)) {
      return Promise.resolve(state.adhkarDetailCache.get(key));
    }
    if (state.adhkarDetailInflight.has(key)) {
      return state.adhkarDetailInflight.get(key);
    }
    const request = fetch(`/api/adhkar/category/${encodeURIComponent(categoryId)}?day=${encodeURIComponent(day)}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) state.adhkarDetailCache.set(key, data);
        return data;
      })
      .catch(() => null)
      .finally(() => {
        state.adhkarDetailInflight.delete(key);
      });
    state.adhkarDetailInflight.set(key, request);
    return request;
  }

  function applyAdhkarDetailPayload(data, { overrideIndex = null } = {}) {
    if (!data || !data.category || !data.progress) return;
    const cacheKey = adhkarDetailKey(data.category.id, data.progress.day_date || localDayStr());
    state.adhkarDetailCache.set(cacheKey, data);
    state.adhkarActiveCategory = data.category;
    state.adhkarActiveProgress = {
      day_date: data.progress.day_date || localDayStr(),
      category_id: data.category.id,
      current_index: Number(data.progress.current_index) || 0,
      counts: { ...(data.progress.counts || {}) },
      completed: Boolean(data.progress.completed),
    };
    if (overrideIndex != null && Number.isFinite(overrideIndex)) {
      const clamped = Math.max(0, Math.min(data.category.items.length - 1, Math.floor(overrideIndex)));
      state.adhkarActiveProgress.current_index = clamped;
    }
    if (data.wird) {
      state.adhkarWird = data.wird;
      syncAllNotifications();
      refreshHomeWirdCard();
    }

    if (state.adhkarActiveProgress.completed && overrideIndex == null) {
      renderAdhkarCompletion();
    } else {
      setAdhkarSubView("reader");
      renderCurrentDhikrCard();
    }
  }

  async function openAdhkarCategory(categoryId, { overrideIndex = null } = {}) {
    const day = localDayStr();
    showView("adhkar");
    const cached = state.adhkarDetailCache.get(adhkarDetailKey(categoryId, day));
    if (cached) {
      applyAdhkarDetailPayload(cached, { overrideIndex });
      return;
    }
    const data = await prefetchAdhkarCategory(categoryId, day);
    if (!data) return;
    applyAdhkarDetailPayload(data, { overrideIndex });
  }

  function countCompletedItemsInActive() {
    const cat = state.adhkarActiveCategory;
    const prog = state.adhkarActiveProgress;
    if (!cat || !prog) return 0;
    let done = 0;
    for (const it of cat.items) {
      if ((Number(prog.counts[String(it.index)]) || 0) >= it.count) done += 1;
    }
    return done;
  }

  function renderCurrentDhikrCard() {
    const cat = state.adhkarActiveCategory;
    const prog = state.adhkarActiveProgress;
    if (!cat || !prog || !cat.items.length) return;

    const idx = Math.max(0, Math.min(cat.items.length - 1, prog.current_index));
    prog.current_index = idx;
    const item = cat.items[idx];
    const doneTaps = Math.max(0, Math.min(item.count, Number(prog.counts[String(item.index)]) || 0));
    const remaining = Math.max(0, item.count - doneTaps);
    const isItemDone = remaining === 0;

    // Header progress
    const totalDoneItems = countCompletedItemsInActive();
    const catPct = Math.round((totalDoneItems / cat.items.length) * 100);
    els.dhikrStepLabel.textContent = `${toArabicDigits(idx + 1)} / ${toArabicDigits(cat.items.length)}`;
    els.dhikrCatProgressBar.style.width = `${catPct}%`;

    // Show chapter tag when category spans multiple chapters
    if ((cat.chapters || []).length > 1 && item.chapter) {
      els.dhikrChapterTag.textContent = item.chapter;
      els.dhikrChapterTag.classList.remove("hidden");
    } else {
      els.dhikrChapterTag.classList.add("hidden");
    }

    // Card content
    els.dhikrCard.classList.toggle("is-item-done", isItemDone);
    els.dhikrRepeatPill.textContent = `التكرار: ${formatRepeatAr(item.count)}`;
    els.dhikrDonePill.classList.toggle("hidden", !isItemDone);
    els.dhikrText.textContent = item.text;

    if (item.reference) {
      els.dhikrReferenceText.textContent = item.reference;
      els.dhikrReferenceBox.classList.remove("hidden");
    } else {
      els.dhikrReferenceBox.classList.add("hidden");
    }

    // Circular ring progress (fills up from 0 -> 100% as taps progress)
    const ratio = item.count > 0 ? doneTaps / item.count : 1;
    const offset = DHIKR_RING_CIRCUMFERENCE * (1 - ratio);
    els.dhikrRingFill.setAttribute("stroke-dasharray", DHIKR_RING_CIRCUMFERENCE.toFixed(2));
    els.dhikrRingFill.setAttribute("stroke-dashoffset", offset.toFixed(2));

    els.btnDhikrCount.classList.toggle("is-complete", isItemDone);
    if (isItemDone) {
      els.dhikrRemainingNum.textContent = "✓";
      els.dhikrRemainingCaption.textContent = "أُكمل";
      els.btnDhikrCount.setAttribute("aria-label", "أُكمل هذا الذكر");
    } else {
      els.dhikrRemainingNum.textContent = toArabicDigits(remaining);
      els.dhikrRemainingCaption.textContent = item.count > 1 ? `متبقي من ${toArabicDigits(item.count)}` : "اضغط للإتمام";
      els.btnDhikrCount.setAttribute("aria-label", `اضغط للعد، المتبقي ${toArabicDigits(remaining)}`);
    }

    els.btnDhikrPrev.disabled = idx <= 0;
    els.btnDhikrNext.textContent = idx >= cat.items.length - 1 ? "إنهاء" : "التالي";
  }

  async function persistActiveAdhkarProgress() {
    const cat = state.adhkarActiveCategory;
    const prog = state.adhkarActiveProgress;
    if (!cat || !prog) return null;
    const res = await fetch(`/api/adhkar/progress/${encodeURIComponent(cat.id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        day: prog.day_date || localDayStr(),
        current_index: prog.current_index,
        counts: prog.counts,
      }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    state.adhkarActiveProgress = data.progress;
    const detailCacheKey = adhkarDetailKey(cat.id, data.progress.day_date || localDayStr());
    const cachedDetail = state.adhkarDetailCache.get(detailCacheKey);
    if (cachedDetail) {
      cachedDetail.progress = data.progress;
      if (data.wird) cachedDetail.wird = data.wird;
    }
    if (data.wird) {
      state.adhkarWird = data.wird;
      syncAllNotifications();
      refreshHomeWirdCard();
    }
    // Keep cached category summary synchronized
    const summary = state.adhkarCategories.find((c) => c.id === cat.id);
    if (summary) {
      const doneItems = countCompletedItemsInActive();
      summary.done_items = doneItems;
      summary.completed = Boolean(data.progress.completed);
      summary.in_progress = !summary.completed && (doneItems > 0 || Object.values(data.progress.counts || {}).some((v) => v > 0));
      summary.current_index = data.progress.current_index;
      state.adhkarGridRendered = false;
      refreshHomeWirdCard();
    }
    return data;
  }

  function renderAdhkarCompletion() {
    const cat = state.adhkarActiveCategory;
    const wird = state.adhkarWird || {};
    setAdhkarSubView("complete");
    els.adhkarCompleteTitle.textContent = cat ? cat.completion_ar : "أكملت الأذكار ✓";

    const streak = Number(wird.streak_days) || 0;
    if (wird.today_both_done) {
      els.adhkarCompleteSubtitle.textContent = "أتممت ورد الصباح والمساء اليوم بحمد الله.";
      els.adhkarCompleteStreak.textContent = `سلسلة الالتزام: ${formatStreakAr(streak)}`;
      els.adhkarCompleteStreak.classList.remove("hidden");
    } else if (cat && cat.is_daily_wird) {
      const otherLabel = cat.id === "morning" ? "أذكار المساء" : "أذكار الصباح";
      els.adhkarCompleteSubtitle.textContent = `تقبّل الله منك — تبقى ${otherLabel} لإتمام ورد اليوم.`;
      els.adhkarCompleteStreak.textContent = `سلسلة الالتزام الحالية: ${formatStreakAr(streak)}`;
      els.adhkarCompleteStreak.classList.remove("hidden");
    } else {
      els.adhkarCompleteSubtitle.textContent = "تقبّل الله منك وجعلها في ميزان حسناتك.";
      if (streak > 0) {
        els.adhkarCompleteStreak.textContent = `سلسلة ورد اليوم: ${formatStreakAr(streak)}`;
        els.adhkarCompleteStreak.classList.remove("hidden");
      } else {
        els.adhkarCompleteStreak.classList.add("hidden");
      }
    }
  }

  function findNextUnfinishedIndex(cat, prog, fromIdx) {
    for (let i = fromIdx + 1; i < cat.items.length; i++) {
      const it = cat.items[i];
      if ((Number(prog.counts[String(it.index)]) || 0) < it.count) return i;
    }
    for (let i = 0; i < fromIdx; i++) {
      const it = cat.items[i];
      if ((Number(prog.counts[String(it.index)]) || 0) < it.count) return i;
    }
    return -1;
  }

  async function handleDhikrCountTap() {
    const cat = state.adhkarActiveCategory;
    const prog = state.adhkarActiveProgress;
    if (!cat || !prog) return;
    if (state.adhkarAutoAdvanceTimer) {
      clearTimeout(state.adhkarAutoAdvanceTimer);
      state.adhkarAutoAdvanceTimer = null;
    }

    const idx = prog.current_index;
    const item = cat.items[idx];
    const key = String(item.index);
    const currentTaps = Number(prog.counts[key]) || 0;

    // Gentle visual pulse (strictly vibration-free)
    els.btnDhikrCount.classList.add("is-tapped");
    setTimeout(() => els.btnDhikrCount.classList.remove("is-tapped"), 130);

    if (currentTaps < item.count) {
      prog.counts[key] = currentTaps + 1;
      const justFinishedItem = prog.counts[key] >= item.count;
      const nextUnfinished = justFinishedItem ? findNextUnfinishedIndex(cat, prog, idx) : idx;
      const allDone = justFinishedItem && nextUnfinished === -1;

      if (justFinishedItem && !allDone) {
        // Save the upcoming index so closing right after finishing resumes on the next dhikr
        const savedIdx = nextUnfinished;
        prog.current_index = idx;
        renderCurrentDhikrCard();
        prog.current_index = savedIdx;
        await persistActiveAdhkarProgress();
        state.adhkarAutoAdvanceTimer = setTimeout(() => {
          state.adhkarAutoAdvanceTimer = null;
          if (state.currentView === "adhkar" && state.adhkarSubView === "reader") {
            renderCurrentDhikrCard();
          }
        }, 550);
      } else {
        renderCurrentDhikrCard();
        await persistActiveAdhkarProgress();
        if (allDone) {
          state.adhkarAutoAdvanceTimer = setTimeout(() => {
            state.adhkarAutoAdvanceTimer = null;
            if (state.currentView === "adhkar" && state.adhkarSubView === "reader") {
              renderAdhkarCompletion();
            }
          }, 550);
        }
      }
    } else {
      // Already completed this dhikr: move gently to next unfinished or completion
      const nextUnfinished = findNextUnfinishedIndex(cat, prog, idx);
      if (nextUnfinished === -1) {
        renderAdhkarCompletion();
      } else {
        prog.current_index = nextUnfinished;
        renderCurrentDhikrCard();
        await persistActiveAdhkarProgress();
      }
    }
  }

  async function navigateDhikr(delta) {
    const cat = state.adhkarActiveCategory;
    const prog = state.adhkarActiveProgress;
    if (!cat || !prog) return;
    if (state.adhkarAutoAdvanceTimer) {
      clearTimeout(state.adhkarAutoAdvanceTimer);
      state.adhkarAutoAdvanceTimer = null;
    }
    const nextIdx = prog.current_index + delta;
    if (nextIdx >= cat.items.length) {
      if (countCompletedItemsInActive() >= cat.items.length) {
        renderAdhkarCompletion();
      }
      return;
    }
    if (nextIdx < 0) return;
    prog.current_index = nextIdx;
    renderCurrentDhikrCard();
    await persistActiveAdhkarProgress();
  }

  async function resetActiveAdhkarCategory() {
    const cat = state.adhkarActiveCategory;
    if (!cat) return;
    const day = localDayStr();
    const res = await fetch(`/api/adhkar/progress/${encodeURIComponent(cat.id)}/reset`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ day }),
    });
    if (!res.ok) return;
    const data = await res.json();
    state.adhkarActiveProgress = data.progress;
    const detailCacheKey = adhkarDetailKey(cat.id, data.progress.day_date || localDayStr());
    const cachedDetail = state.adhkarDetailCache.get(detailCacheKey);
    if (cachedDetail) {
      cachedDetail.progress = data.progress;
      if (data.wird) cachedDetail.wird = data.wird;
    }
    if (data.wird) {
      state.adhkarWird = data.wird;
      refreshHomeWirdCard();
      syncAllNotifications();
    }
    setAdhkarSubView("reader");
    renderCurrentDhikrCard();
    loadAdhkarCategories({ force: true });
  }

  els.btnDhikrCount.addEventListener("click", handleDhikrCountTap);
  els.btnDhikrPrev.addEventListener("click", () => navigateDhikr(-1));
  els.btnDhikrNext.addEventListener("click", () => navigateDhikr(1));
  els.btnDhikrResetCat.addEventListener("click", resetActiveAdhkarCategory);

  els.btnWirdMorning.addEventListener("click", () => openAdhkarCategory("morning"));
  els.btnWirdEvening.addEventListener("click", () => openAdhkarCategory("evening"));
  els.btnHomeAllAdhkar.addEventListener("click", () => {
    setAdhkarSubView("categories");
    showView("adhkar");
  });

  els.btnCompleteToCats.addEventListener("click", () => {
    setAdhkarSubView("categories");
    loadAdhkarCategories();
  });
  els.btnCompleteRepeat.addEventListener("click", resetActiveAdhkarCategory);
  els.btnCompleteHome.addEventListener("click", () => {
    setAdhkarSubView("categories");
    showView("home", { pushPrev: false });
  });

  // Touch swipe navigation on the calm Dhikr card (RTL: swipe left = previous, swipe right = next; allow intuitive both)
  els.dhikrCard.addEventListener("touchstart", (ev) => {
    if (!ev.touches || ev.touches.length !== 1) return;
    state.adhkarTouchStartX = ev.touches[0].clientX;
    state.adhkarTouchStartY = ev.touches[0].clientY;
  }, { passive: true });

  els.dhikrCard.addEventListener("touchend", (ev) => {
    if (state.adhkarTouchStartX == null || !ev.changedTouches || !ev.changedTouches.length) return;
    const dx = ev.changedTouches[0].clientX - state.adhkarTouchStartX;
    const dy = ev.changedTouches[0].clientY - state.adhkarTouchStartY;
    state.adhkarTouchStartX = null;
    state.adhkarTouchStartY = null;
    if (Math.abs(dx) < 48 || Math.abs(dx) < Math.abs(dy) * 1.2) return;
    // In RTL reading flow, swiping right advances to next dhikr, swiping left returns to previous
    if (dx > 0) navigateDhikr(1);
    else navigateDhikr(-1);
  }, { passive: true });

  // Keyboard shortcuts when reading adhkar (RTL arrows + Space to count)
  document.addEventListener("keydown", (ev) => {
    if (state.currentView !== "adhkar" || state.adhkarSubView !== "reader") return;
    if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA" || ev.target.tagName === "SELECT")) return;
    if (ev.key === "ArrowLeft") {
      ev.preventDefault();
      navigateDhikr(1);
    } else if (ev.key === "ArrowRight") {
      ev.preventDefault();
      navigateDhikr(-1);
    } else if (ev.key === " " && ev.target !== els.btnDhikrCount) {
      ev.preventDefault();
      handleDhikrCountTap();
    }
  });

  // ---------- Offline Local Notifications (Android Native + Desktop Web) ----------
  function parseHHMM(val, fallback) {
    const raw = String(val || "").trim();
    const parts = raw.split(":");
    if (parts.length === 2) {
      const h = parseInt(parts[0], 10);
      const m = parseInt(parts[1], 10);
      if (Number.isInteger(h) && Number.isInteger(m) && h >= 0 && h <= 23 && m >= 0 && m <= 59) {
        return [h, m];
      }
    }
    const [fh, fm] = fallback.split(":");
    return [parseInt(fh, 10), parseInt(fm, 10)];
  }

  function nextDailyTriggerDate(now, hhmm, fallback, completedToday) {
    const [h, m] = parseHHMM(hhmm, fallback);
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate(), h, m, 0, 0);
    if (completedToday || d.getTime() <= now.getTime()) {
      d.setDate(d.getDate() + 1);
    }
    return d;
  }

  function computeUpcomingReminders(now = new Date()) {
    const s = state.settings || {};
    const adhkarWird = state.adhkarWird || {};
    const quranToday = (state.quranWird && state.quranWird.today) || {};
    const legacyAdhkar = Boolean(s.adhkar_reminders_enabled);
    const morningOn = s.adhkar_morning_reminder_enabled !== undefined ? Boolean(s.adhkar_morning_reminder_enabled) : legacyAdhkar;
    const eveningOn = s.adhkar_evening_reminder_enabled !== undefined ? Boolean(s.adhkar_evening_reminder_enabled) : legacyAdhkar;
    const reminders = [];
    const hhmm = (val, fallback) => {
      const [h, m] = parseHHMM(val, fallback);
      return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
    };

    if (morningOn) {
      const time = hhmm(s.adhkar_morning_time, "06:00");
      const t = nextDailyTriggerDate(now, time, "06:00", Boolean(adhkarWird.morning_done));
      reminders.push({
        id: 1001,
        key: "adhkar_morning",
        action: "adhkar_morning",
        title: "أذكار الصباح",
        body: "صباح النور — حان وقت أذكار الصباح.",
        triggerAtMs: t.getTime(),
        time,
        isFollowup: false,
      });
    }

    if (eveningOn) {
      const time = hhmm(s.adhkar_evening_time, "17:00");
      const t = nextDailyTriggerDate(now, time, "17:00", Boolean(adhkarWird.evening_done));
      reminders.push({
        id: 1002,
        key: "adhkar_evening",
        action: "adhkar_evening",
        title: "أذكار المساء",
        body: "مساء الخير — حان وقت أذكار المساء.",
        triggerAtMs: t.getTime(),
        time,
        isFollowup: false,
      });
    }

    if (Boolean(s.quran_reminder_enabled)) {
      const wirdDone = Boolean(quranToday.completed);
      const wirdTime = hhmm(s.quran_reminder_time, "18:00");
      const mainTrigger = nextDailyTriggerDate(now, wirdTime, "18:00", wirdDone);
      reminders.push({
        id: 1003,
        key: "quran_wird",
        action: "quran_wird",
        title: "وقت وردك القرآني",
        body: "افتح مصحفك وأكمل وردك اليومي من حيث توقفت.",
        triggerAtMs: mainTrigger.getTime(),
        time: wirdTime,
        isFollowup: false,
      });

      const delayHours = s.quran_followup_enabled === false ? 0 : (parseInt(s.quran_followup_delay_hours, 10) || 0);
      if (delayHours > 0) {
        const [h, m] = parseHHMM(wirdTime, "18:00");
        const todayWird = new Date(now.getFullYear(), now.getMonth(), now.getDate(), h, m, 0, 0);
        const todayFollowup = new Date(todayWird.getTime() + delayHours * 3600 * 1000);
        const followupTrigger = (!wirdDone && todayFollowup.getTime() > now.getTime())
          ? todayFollowup
          : new Date(mainTrigger.getTime() + delayHours * 3600 * 1000);
        const fh = followupTrigger.getHours();
        const fm = followupTrigger.getMinutes();
        reminders.push({
          id: 1004,
          key: "quran_wird_followup",
          action: "quran_wird",
          title: "تذكير لطيف بوردك القرآني",
          body: "لم يُسجَّل إتمام وردك اليوم بعد — دقائق قليلة تكفي.",
          triggerAtMs: followupTrigger.getTime(),
          time: `${String(fh).padStart(2, "0")}:${String(fm).padStart(2, "0")}`,
          isFollowup: true,
        });
      }
    }

    // Opt-in Fasting: Monday & Thursday (day before: Sunday=0, Wednesday=3 in JS getDay())
    if (Boolean(s.fasting_mon_thu_enabled)) {
      const fTime = hhmm(s.fasting_mon_thu_time, "18:00");
      const [fh, fm] = parseHHMM(fTime, "18:00");
      for (let offset = 0; offset < 8; offset += 1) {
        const cand = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset, fh, fm, 0, 0);
        const dow = cand.getDay(); // 0=Sun (for Mon), 3=Wed (for Thu)
        if ((dow === 0 || dow === 3) && cand.getTime() > now.getTime()) {
          const dayAr = dow === 0 ? "الاثنين" : "الخميس";
          reminders.push({
            id: 1107,
            key: "fasting_mon_thu",
            action: "fasting",
            title: `تذكير بصيام يوم ${dayAr}`,
            body: `غداً ${dayAr} — صيام نافلة مبارك بإذن الله.`,
            triggerAtMs: cand.getTime(),
            time: fTime,
            isFollowup: false,
          });
          break;
        }
      }
    }

    // Opt-in Friday: Surah Al-Kahf (Friday=5 in JS getDay())
    if (Boolean(s.friday_kahf_enabled)) {
      const kTime = hhmm(s.friday_kahf_time, "09:00");
      const [kh, km] = parseHHMM(kTime, "09:00");
      for (let offset = 0; offset < 8; offset += 1) {
        const cand = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset, kh, km, 0, 0);
        if (cand.getDay() === 5 && cand.getTime() > now.getTime()) {
          reminders.push({
            id: 1108,
            key: "friday_kahf",
            action: "friday_kahf",
            title: "قراءة سورة الكهف",
            body: "جمعة مباركة — لا تنسَ قراءة سورة الكهف نورٌ ما بين الجمعتين.",
            triggerAtMs: cand.getTime(),
            time: kTime,
            isFollowup: false,
          });
          break;
        }
      }
    }

    // Opt-in Salawat on the Prophet (daily OR Friday only, adjustable count & time, no nagging repeats)
    if (Boolean(s.friday_salawat_enabled)) {
      const sTime = hhmm(s.friday_salawat_time, "14:00");
      const [sh, sm] = parseHHMM(sTime, "14:00");
      const sched = s.salawat_schedule === "daily" ? "daily" : "friday";
      const targetCnt = Math.max(1, Math.min(100000, parseInt(s.salawat_target_count, 10) || 100));
      const salawatTitle = "صلِّ على النبي ﷺ";
      const salawatBody = `صلِّ على النبي ﷺ — وردك اليوم ${toArabicDigits(targetCnt)} مرة.`;
      if (sched === "daily") {
        const cand = nextDailyTriggerDate(now, sTime, "14:00", false);
        reminders.push({
          id: 1109,
          key: "salawat_daily",
          action: "friday_salawat",
          repeatMode: "daily",
          title: salawatTitle,
          body: salawatBody,
          triggerAtMs: cand.getTime(),
          time: sTime,
          isFollowup: false,
        });
      } else {
        for (let offset = 0; offset < 8; offset += 1) {
          const cand = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset, sh, sm, 0, 0);
          if (cand.getDay() === 5 && cand.getTime() > now.getTime()) {
            reminders.push({
              id: 1109,
              key: "friday_salawat",
              action: "friday_salawat",
              repeatMode: "friday",
              title: salawatTitle,
              body: salawatBody,
              triggerAtMs: cand.getTime(),
              time: sTime,
              isFollowup: false,
            });
            break;
          }
        }
      }
    }
    return reminders;
  }

  function salawatTodayKey() {
    return `tasmee3_salawat_count_${localDayStr(new Date())}`;
  }

  function getSalawatCountToday() {
    try {
      return Math.max(0, parseInt(localStorage.getItem(salawatTodayKey()) || "0", 10) || 0);
    } catch (_) {
      return 0;
    }
  }

  function setSalawatCountToday(val) {
    try {
      localStorage.setItem(salawatTodayKey(), String(Math.max(0, val)));
    } catch (_) {}
  }

  function renderSalawatCounter() {
    const target = Math.max(1, Math.min(100000, parseInt((state.settings && state.settings.salawat_target_count) || 100, 10) || 100));
    const current = getSalawatCountToday();
    const pct = Math.min(100, Math.round((current / target) * 100));
    const done = current >= target;
    if (els.salawatTapCount) els.salawatTapCount.textContent = toArabicDigits(current);
    if (els.salawatProgressText) els.salawatProgressText.textContent = `${toArabicDigits(current)} / ${toArabicDigits(target)}`;
    if (els.salawatProgressPct) els.salawatProgressPct.textContent = `${toArabicDigits(pct)}٪`;
    if (els.salawatProgressFill) els.salawatProgressFill.style.width = `${pct}%`;
    if (els.salawatDoneBanner) els.salawatDoneBanner.classList.toggle("hidden", !done);
    if (els.btnSalawatTap) els.btnSalawatTap.classList.toggle("is-done", done);
  }

  function openSalawatView() {
    renderSalawatCounter();
    showView("salawat");
  }

  if (els.btnOpenSalawatCounter) {
    els.btnOpenSalawatCounter.addEventListener("click", () => openSalawatView());
  }
  if (els.btnBackSalawat) {
    els.btnBackSalawat.addEventListener("click", () => showView("home"));
  }
  if (els.btnSalawatTap) {
    els.btnSalawatTap.addEventListener("click", () => {
      setSalawatCountToday(getSalawatCountToday() + 1);
      renderSalawatCounter();
    });
  }
  if (els.btnSalawatReset) {
    els.btnSalawatReset.addEventListener("click", () => {
      setSalawatCountToday(0);
      renderSalawatCounter();
    });
  }

  function handleNotificationAction(action) {
    if (!action) return;
    if (action === "adhkar_morning") {
      Promise.resolve(openAdhkarCategory("morning")).catch(() => {});
    } else if (action === "adhkar_evening") {
      Promise.resolve(openAdhkarCategory("evening")).catch(() => {});
    } else if (action === "adhkar_sleep") {
      Promise.resolve(openAdhkarCategory("sleep")).catch(() => {});
    } else if (action === "adhkar_after_prayer") {
      Promise.resolve(openAdhkarCategory("after_prayer")).catch(() => {});
    } else if (String(action).startsWith("adhkar:")) {
      const catId = String(action).slice("adhkar:".length);
      if (catId) Promise.resolve(openAdhkarCategory(catId)).catch(() => {});
    } else if (action === "quran_wird") {
      openQuranView({ mode: "wird" });
    } else if (action === "friday_kahf") {
      // Surah Al-Kahf (Surah 18) starts on Mushaf page 293 — open in free reading mode so wird bookmark stays untouched
      openQuranView({ mode: "free", page: 293 });
    } else if (action === "friday_salawat") {
      openSalawatView();
    }
  }

  function processNotificationAction(action) {
    if (!action) return;
    if (!state.bootDone) {
      state.pendingNotifAction = action;
      return;
    }
    handleNotificationAction(action);
  }

  function setupNotificationActions() {
    const nativeNotif = window.TasmeeNativeNotifications;
    if (!nativeNotif) return;
    if (!state.notifActionsWired) {
      state.notifActionsWired = true;
      if (typeof nativeNotif.onAction === "function") {
        try {
          nativeNotif.onAction((action) => processNotificationAction(action));
        } catch (_) {}
      }
    }
    if (!state.pendingActionFetched && typeof nativeNotif.getPendingAction === "function") {
      state.pendingActionFetched = true;
      try {
        Promise.resolve(nativeNotif.getPendingAction())
          .then((res) => {
            if (res && res.action) processNotificationAction(res.action);
          })
          .catch(() => {});
      } catch (_) {}
    }
  }

  function handleNotificationResume() {
    if (document.visibilityState === "hidden") return;
    if (state.notifResumeTimer) clearTimeout(state.notifResumeTimer);
    state.notifResumeTimer = setTimeout(() => {
      state.notifResumeTimer = null;
      if (state.bootDone) {
        refreshNotifPermissionUI(true);
        syncAllNotifications();
        refreshNotifDiagnostics();
      }
    }, 250);
  }

  window.addEventListener("tasmee3:resume", handleNotificationResume);
  document.addEventListener("visibilitychange", handleNotificationResume);
  window.addEventListener("focus", handleNotificationResume);
  window.addEventListener("tasmee3:native-ready", () => {
    setupNotificationActions();
    if (state.bootDone) {
      syncAllNotifications();
      refreshNotifPermissionUI(true);
      refreshNotifDiagnostics();
    }
  });

  function checkDesktopLocalReminders() {
    if (window.TasmeeNativeNotifications) return;
    if (!("Notification" in window) || Notification.permission !== "granted") return;

    const now = new Date();
    const today = localDayStr(now);
    const nowHHMM = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    const s = state.settings || {};
    const adhkarWird = state.adhkarWird || {};
    const quranToday = (state.quranWird && state.quranWird.today) || {};
    const legacyAdhkar = Boolean(s.adhkar_reminders_enabled);
    const morningOn = s.adhkar_morning_reminder_enabled !== undefined ? Boolean(s.adhkar_morning_reminder_enabled) : legacyAdhkar;
    const eveningOn = s.adhkar_evening_reminder_enabled !== undefined ? Boolean(s.adhkar_evening_reminder_enabled) : legacyAdhkar;

    const slots = [];
    if (morningOn) {
      slots.push({
        key: "adhkar_morning",
        time: s.adhkar_morning_time || "06:00",
        done: Boolean(adhkarWird.morning_done),
        title: "أذكار الصباح",
        body: "صباح النور — حان وقت أذكار الصباح.",
        action: "adhkar_morning",
      });
    }
    if (eveningOn) {
      slots.push({
        key: "adhkar_evening",
        time: s.adhkar_evening_time || "17:00",
        done: Boolean(adhkarWird.evening_done),
        title: "أذكار المساء",
        body: "مساء الخير — حان وقت أذكار المساء.",
        action: "adhkar_evening",
      });
    }
    if (Boolean(s.quran_reminder_enabled)) {
      const wirdTime = s.quran_reminder_time || "18:00";
      const wirdDone = Boolean(quranToday.completed);
      slots.push({
        key: "quran_wird",
        time: wirdTime,
        done: wirdDone,
        title: "وقت وردك القرآني",
        body: "افتح مصحفك وأكمل وردك اليومي من حيث توقفت.",
        action: "quran_wird",
      });
      const delayHours = s.quran_followup_enabled === false ? 0 : (parseInt(s.quran_followup_delay_hours, 10) || 0);
      if (delayHours > 0) {
        const [h, m] = parseHHMM(wirdTime, "18:00");
        const fH = (h + delayHours) % 24;
        const fHHMM = `${String(fH).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
        slots.push({
          key: "quran_wird_followup",
          time: fHHMM,
          done: wirdDone,
          title: "تذكير لطيف بوردك القرآني",
          body: "لم يُسجَّل إتمام وردك اليوم بعد — دقائق قليلة تكفي.",
          action: "quran_wird",
        });
      }
    }

    if (Boolean(s.fasting_mon_thu_enabled)) {
      const dow = now.getDay(); // 0=Sun (for Mon), 3=Wed (for Thu)
      if (dow === 0 || dow === 3) {
        const dayAr = dow === 0 ? "الاثنين" : "الخميس";
        slots.push({
          key: "fasting_mon_thu",
          time: s.fasting_mon_thu_time || "18:00",
          done: false,
          title: `تذكير بصيام يوم ${dayAr}`,
          body: `غداً ${dayAr} — صيام نافلة مبارك بإذن الله.`,
          action: "fasting",
        });
      }
    }
    if (Boolean(s.friday_kahf_enabled) && now.getDay() === 5) {
      slots.push({
        key: "friday_kahf",
        time: s.friday_kahf_time || "09:00",
        done: false,
        title: "قراءة سورة الكهف",
        body: "جمعة مباركة — لا تنسَ قراءة سورة الكهف نورٌ ما بين الجمعتين.",
        action: "friday_kahf",
      });
    }
    if (Boolean(s.friday_salawat_enabled)) {
      const sched = s.salawat_schedule === "daily" ? "daily" : "friday";
      if (sched === "daily" || now.getDay() === 5) {
        const targetCnt = Math.max(1, Math.min(100000, parseInt(s.salawat_target_count, 10) || 100));
        slots.push({
          key: sched === "daily" ? "salawat_daily" : "friday_salawat",
          time: s.friday_salawat_time || "14:00",
          done: false,
          title: "صلِّ على النبي ﷺ",
          body: `صلِّ على النبي ﷺ — وردك اليوم ${toArabicDigits(targetCnt)} مرة.`,
          action: "friday_salawat",
        });
      }
    }

    for (const slot of slots) {
      if (slot.done || nowHHMM !== slot.time) continue;
      const lsKey = `tasmee3_reminded_${today}_${slot.key}`;
      try {
        if (localStorage.getItem(lsKey) === "1") continue;
        localStorage.setItem(lsKey, "1");
      } catch (_) {}
      try {
        const n = new Notification(slot.title, {
          body: slot.body,
          icon: "/static/brand/favicon-192.png",
          dir: "rtl",
          lang: "ar",
        });
        n.onclick = () => {
          window.focus();
          handleNotificationAction(slot.action);
          n.close();
        };
      } catch (_) {}
    }
  }

  function syncAllNotifications() {
    if (state.adhkarReminderTimer) {
      clearInterval(state.adhkarReminderTimer);
      state.adhkarReminderTimer = null;
    }
    const reminders = computeUpcomingReminders();
    state.lastNotifReminders = reminders;
    state.lastNotifSyncAt = Date.now();
    state.lastNotifSyncCount = reminders.length;
    const nativeNotif = window.TasmeeNativeNotifications;
    if (nativeNotif) {
      try {
        Promise.resolve(nativeNotif.syncSchedule(reminders))
          .then((res) => {
            if (res && typeof res.scheduled === "number") state.lastNotifSyncCount = res.scheduled;
            refreshNotifDiagnostics();
          })
          .catch(() => {});
      } catch (_) {}
      refreshNotifDiagnostics();
      return;
    }
    const s = state.settings || {};
    const anyOn = Boolean(
      s.adhkar_morning_reminder_enabled ||
      s.adhkar_evening_reminder_enabled ||
      s.adhkar_reminders_enabled ||
      s.quran_reminder_enabled ||
      s.fasting_mon_thu_enabled ||
      s.friday_kahf_enabled ||
      s.friday_salawat_enabled
    );
    if (!anyOn) return;
    checkDesktopLocalReminders();
    state.adhkarReminderTimer = setInterval(checkDesktopLocalReminders, 30000);
  }

  // ---------- Quran Daily Wird, Mushaf Pages & Khatmah ----------
  function formatPagesAr(n) {
    const num = Number(n) || 0;
    if (num === 1) return "صفحة واحدة";
    if (num === 2) return "صفحتان";
    if (num >= 3 && num <= 10) return `${toArabicDigits(num)} صفحات`;
    return `${toArabicDigits(num)} صفحة`;
  }

  function formatQuranPercentAr(value) {
    const n = Number(value) || 0;
    const rounded = Math.round(n * 10) / 10;
    const text = Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
    return `${toArabicDigits(text).replace(".", "٫")}٪`;
  }

  function formatQuranDateAr(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(`${String(iso).slice(0, 10)}T00:00:00`);
      if (Number.isNaN(d.getTime())) return String(iso);
      return d.toLocaleDateString("ar-EG", { day: "numeric", month: "long", year: "numeric" });
    } catch (_) {
      return String(iso);
    }
  }

  function formatQuranBookmarkLabel(bm) {
    if (!bm) return "لم تحدد موضع توقف بعد";
    const surahName = bm.surah_name_ar || `سورة ${toArabicDigits(bm.surah || 1)}`;
    const juzPart = bm.juz ? ` • الجزء ${toArabicDigits(bm.juz)}` : "";
    return `${surahName} ${toArabicDigits(bm.surah || 1)}:${toArabicDigits(bm.ayah || 1)} • صفحة ${toArabicDigits(bm.page || 1)}${juzPart}`;
  }

  function parseQuranNumber(value) {
    const normalized = String(value == null ? "" : value)
      .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
      .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
      .trim();
    if (!/^\d+$/.test(normalized)) return null;
    return parseInt(normalized, 10);
  }

  function normalizeQuranSearchText(value) {
    return String(value || "")
      .replace(/[\u064B-\u065F\u0670\u06D6-\u06ED]/g, "")
      .replace(/[أإآٱ]/g, "ا")
      .replace(/ى/g, "ي")
      .replace(/ة/g, "ه")
      .toLowerCase()
      .trim();
  }

  let quranToastTimer = null;
  function showQuranToast(message) {
    if (!els.quranToast) return;
    els.quranToast.textContent = message;
    els.quranToast.classList.add("is-visible");
    if (quranToastTimer) clearTimeout(quranToastTimer);
    quranToastTimer = setTimeout(() => {
      if (els.quranToast) els.quranToast.classList.remove("is-visible");
    }, 2200);
  }

  function closeQuranSheets() {
    if (els.quranJumpSheet) els.quranJumpSheet.classList.add("hidden");
    if (els.quranWirdSheet) els.quranWirdSheet.classList.add("hidden");
    if (els.quranNoteSheet) els.quranNoteSheet.classList.add("hidden");
    if (els.quranSavedSheet) els.quranSavedSheet.classList.add("hidden");
    if (els.quranAyahTapBar) els.quranAyahTapBar.classList.add("hidden");
    if (els.reciterPickerSheet) els.reciterPickerSheet.classList.add("hidden");
    try {
      if (previewAudio && !previewAudio.paused) previewAudio.pause();
    } catch (_) {}
    document.body.classList.remove("quran-sheet-open");
  }

  function anyQuranSheetOpen() {
    return Boolean(
      (els.quranJumpSheet && !els.quranJumpSheet.classList.contains("hidden")) ||
        (els.quranWirdSheet && !els.quranWirdSheet.classList.contains("hidden")) ||
        (els.quranNoteSheet && !els.quranNoteSheet.classList.contains("hidden")) ||
        (els.quranSavedSheet && !els.quranSavedSheet.classList.contains("hidden")) ||
        (els.quranAyahTapBar && !els.quranAyahTapBar.classList.contains("hidden")) ||
        (els.reciterPickerSheet && !els.reciterPickerSheet.classList.contains("hidden"))
    );
  }

  function openQuranSheet(sheetEl) {
    if (!sheetEl) return;
    closeQuranSheets();
    sheetEl.classList.remove("hidden");
    document.body.classList.add("quran-sheet-open");
  }

  function fetchQuranPageData(pageNumber) {
    const cache = state.quranPageCache;
    if (cache.has(pageNumber)) return Promise.resolve(cache.get(pageNumber));
    const inflight = state.quranPageInflight;
    if (inflight.has(pageNumber)) return inflight.get(pageNumber);
    const promise = fetch(`/api/quran/page/${pageNumber}`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        cache.set(pageNumber, data);
        return data;
      })
      .finally(() => {
        inflight.delete(pageNumber);
      });
    inflight.set(pageNumber, promise);
    return promise;
  }

  function prefetchQuranNeighbors(page) {
    const total = Number((state.quranWird && state.quranWird.page_count) || 604);
    const neighbors = [];
    if (page + 1 <= total) neighbors.push(page + 1);
    if (page - 1 >= 1) neighbors.push(page - 1);
    for (const p of neighbors) {
      if (!state.quranPageCache.has(p) && !state.quranPageInflight.has(p)) {
        fetchQuranPageData(p).catch(() => {});
      }
    }
  }

  function animateQuranPage(direction) {
    const sheet = els.quranPageSheet;
    if (!sheet) return;
    sheet.classList.remove("is-page-next", "is-page-prev");
    if (!direction) return;
    void sheet.offsetWidth;
    sheet.classList.add(direction === "next" ? "is-page-next" : "is-page-prev");
    window.setTimeout(() => sheet.classList.remove("is-page-next", "is-page-prev"), 260);
  }

  function goQuranPrevPage() {
    if (!state.quranPage) return;
    if (state.quranPage.page > 1) loadQuranPage(state.quranPage.page - 1);
  }

  function goQuranNextPage() {
    if (!state.quranPage) return;
    const total = Number((state.quranWird && state.quranWird.page_count) || state.quranPage.page_count || 604);
    if (state.quranPage.page < total) loadQuranPage(state.quranPage.page + 1);
  }

  function initQuranFontSize() {
    try {
      const saved = parseFloat(localStorage.getItem("tasmee3_quran_font_size"));
      if (Number.isFinite(saved)) {
        state.quranFontSize = Math.min(3.2, Math.max(1.45, saved));
      }
    } catch (_) {}
    applyQuranFontSize();
  }

  function applyQuranFontSize() {
    if (els.quranPageSurahs) {
      els.quranPageSurahs.style.setProperty("--quran-font-size", `${state.quranFontSize}rem`);
    }
    if (els.quranFontSizeLabel) {
      els.quranFontSizeLabel.textContent = toArabicDigits(state.quranFontSize.toFixed(2)).replace(".", "٫");
    }
  }

  let quranFitRaf = 0;
  let quranFitTimer = 0;
  let quranFitObserver = null;

  function updateQuranChromeMetrics(view) {
    if (!view) return;
    const topbar = view.querySelector(".quran-topbar");
    const bar = view.querySelector(".quran-bottom-bar");
    const nav = view.querySelector(".quran-bottom-nav");
    const topH = topbar ? topbar.offsetHeight : 0;
    const bottomH = ((bar && bar.offsetHeight) || 0) + ((nav && nav.offsetHeight) || 0);
    if (topH > 0) view.style.setProperty("--quran-topbar-h", `${topH}px`);
    if (bottomH > 0) view.style.setProperty("--quran-bottom-h", `${bottomH}px`);
  }

  function quranSafeInset(view, side) {
    try {
      const css = getComputedStyle(view).getPropertyValue(`--quran-safe-${side}`).trim();
      const parsed = parseFloat(css);
      return Number.isFinite(parsed) ? parsed : 0;
    } catch (_) {
      return 0;
    }
  }

  // Fits the whole Mushaf page inside the paper frame without inner scrolling.
  // The user's chosen size is the maximum; dense pages shrink automatically so
  // text, surah band, ayah medallions and the page-number cartouche stay inside
  // the frame on every phone width/orientation and around visible controls.
  function fitQuranPageNow() {
    const host = els.quranPageSurahs;
    const sheet = els.quranPageSheet;
    const view = els.viewQuran;
    if (!host || !sheet || !view || !state.quranPage) return;
    if (view.classList.contains("hidden")) return;
    if (sheet.clientHeight <= 0 || host.clientHeight <= 0) return;

    updateQuranChromeMetrics(view);

    const controlsVisible = view.classList.contains("is-controls-visible");
    const landscapeShort = window.innerHeight <= 520 && window.innerWidth > window.innerHeight;
    const isDesktop = window.innerWidth >= 900 && window.innerHeight >= 560;
    const preferred = Math.min(3.2, Math.max(1.45, Number(state.quranFontSize) || 1.65));
    const maxRem = isDesktop
      ? Math.max(preferred, Math.min(3.1, Math.max(2.4, host.clientHeight / 260)))
      : preferred;
    const baseLineHeight = isDesktop
      ? Number(Math.min(2.18, Math.max(1.94, 1.9 + (host.clientHeight - 560) / 1400)).toFixed(2))
      : 1.9;
    const minRem = 0.44;
    const apply = (rem) => host.style.setProperty("--quran-font-size", `${rem}rem`);
    const resetOverflow = () => {
      host.style.overflowY = "hidden";
      host.style.overflowX = "hidden";
      host.scrollTop = 0;
    };
    const fits = () =>
      host.scrollWidth <= host.clientWidth &&
      host.scrollHeight <= host.clientHeight;

    const search = (min, lineHeight) => {
      resetOverflow();
      host.style.setProperty("--quran-fit-line-height", String(lineHeight));
      apply(maxRem);
      if (fits()) return { fits: true, rem: maxRem, lineHeight };
      apply(min);
      if (!fits()) return { fits: false, rem: min, lineHeight };
      let lo = min;
      let hi = maxRem;
      for (let i = 0; i < 11; i += 1) {
        const mid = (lo + hi) / 2;
        apply(mid);
        if (fits()) lo = mid;
        else hi = mid;
      }
      return { fits: true, rem: lo, lineHeight };
    };

    let result = search(minRem, baseLineHeight);
    if (!result.fits) result = search(minRem, 1.78);

    if (result.fits) {
      let finalRem = Math.floor(result.rem * 1000) / 1000;
      apply(finalRem);
      resetOverflow();
      // Guard against sub-pixel/font-swap rounding: step down slightly if needed.
      for (let i = 0; i < 4 && !fits() && finalRem > minRem; i += 1) {
        finalRem = Math.max(minRem, Math.floor((finalRem - 0.004) * 1000) / 1000);
        apply(finalRem);
      }
      // On desktop/laptop, gently expand line-height to fill remaining vertical
      // whitespace so the mushaf page reads full-height without half-empty gaps.
      // Note: host.scrollHeight is always >= host.clientHeight, so measure the
      // actual rendered content bottom relative to host's top instead.
      const measureContentHeight = () => {
        const last = host.lastElementChild;
        if (!last) return 0;
        return last.getBoundingClientRect().bottom - host.getBoundingClientRect().top;
      };
      if (isDesktop && fits() && measureContentHeight() < host.clientHeight * 0.93) {
        let lhLo = result.lineHeight;
        let lhHi = 2.85;
        for (let i = 0; i < 8; i += 1) {
          const lhMid = Number(((lhLo + lhHi) / 2).toFixed(3));
          host.style.setProperty("--quran-fit-line-height", String(lhMid));
          if (fits()) lhLo = lhMid;
          else lhHi = lhMid;
        }
        host.style.setProperty("--quran-fit-line-height", String(Number(lhLo.toFixed(2))));
      }
      host.dataset.fitOk = fits() ? "1" : "0";
      host.dataset.fitMode = "fit";
      host.dataset.fitFontRem = String(Number(finalRem.toFixed(2)));
      return;
    }

    // Extreme short-landscape + visible controls cannot physically show the
    // densest page at a readable size; keep the readable floor and let only the
    // text column scroll while chrome stays outside it. Auto-hide restores fit.
    apply(minRem);
    host.style.setProperty("--quran-fit-line-height", "1.78");
    if (controlsVisible || landscapeShort) {
      resetOverflow();
      host.style.overflowY = "auto";
      host.style.overflowX = "hidden";
      host.dataset.fitOk = "0";
      host.dataset.fitMode = "scroll";
    } else {
      resetOverflow();
      host.dataset.fitOk = "0";
      host.dataset.fitMode = "overflow";
    }
    host.dataset.fitFontRem = String(Number(minRem.toFixed(2)));
  }

  function scheduleQuranFit() {
    if (quranFitRaf) cancelAnimationFrame(quranFitRaf);
    quranFitRaf = requestAnimationFrame(() => {
      quranFitRaf = 0;
      fitQuranPageNow();
    });
    if (quranFitTimer) clearTimeout(quranFitTimer);
    quranFitTimer = setTimeout(() => {
      quranFitTimer = 0;
      fitQuranPageNow();
    }, 160);
  }

  window.addEventListener("resize", scheduleQuranFit);
  window.addEventListener("orientationchange", () => setTimeout(scheduleQuranFit, 120));
  if (typeof ResizeObserver !== "undefined" && els.viewQuran) {
    quranFitObserver = new ResizeObserver(() => {
      if (state.currentView === "quran") scheduleQuranFit();
    });
    if (els.quranPageSheet) quranFitObserver.observe(els.quranPageSheet);
  }
  if (document.fonts) {
    try {
      document.fonts.load('16px "Amiri Quran Local"').then(() => {
        if (state.currentView === "quran") scheduleQuranFit();
      }).catch(() => {});
      if (document.fonts.addEventListener) {
        document.fonts.addEventListener("loadingdone", () => {
          if (state.currentView === "quran") scheduleQuranFit();
        });
      }
    } catch (_) {}
  }

  function changeQuranFontSize(delta) {
    state.quranFontSize = Math.min(3.2, Math.max(1.45, Number((state.quranFontSize + delta).toFixed(2))));
    try {
      localStorage.setItem("tasmee3_quran_font_size", String(state.quranFontSize));
    } catch (_) {}
    applyQuranFontSize();
    scheduleQuranFit();
  }

  function syncQuranReadModeUI() {
    const isFree = state.quranReadMode === "free";
    const btnWird = $("btn-quran-mode-wird");
    const btnFree = $("btn-quran-mode-free");
    const banner = $("quran-free-banner");
    if (btnWird) {
      btnWird.classList.toggle("is-active", !isFree);
      btnWird.setAttribute("aria-selected", String(!isFree));
    }
    if (btnFree) {
      btnFree.classList.toggle("is-active", isFree);
      btnFree.setAttribute("aria-selected", String(isFree));
    }
    if (banner) {
      banner.classList.toggle("hidden", !isFree);
    }
  }

  function setQuranReadMode(mode, { jumpToBookmark = false } = {}) {
    state.quranReadMode = mode === "free" ? "free" : "wird";
    syncQuranReadModeUI();
    if (state.quranReadMode === "wird" && jumpToBookmark) {
      const bmPage = (state.quranWird && state.quranWird.bookmark && state.quranWird.bookmark.page) || 1;
      loadQuranPage(bmPage, { saveBookmark: false });
    }
  }

  function openQuranView({ mode = "wird", page = null } = {}) {
    state.quranReadMode = mode === "free" ? "free" : "wird";
    const bmPage = state.quranWird && state.quranWird.bookmark && state.quranWird.bookmark.page;
    closeQuranSheets();
    showView("quran", { skipQuranLoad: true });
    syncQuranReadModeUI();
    if (els.viewQuran) {
      els.viewQuran.classList.remove("is-controls-visible");
    }
    refreshQuranDashboard();
    if (page !== null && page !== undefined) {
      loadQuranPage(page, { saveBookmark: false });
    } else if (state.quranReadMode === "wird" && bmPage) {
      loadQuranPage(bmPage, { saveBookmark: false });
    } else if (!state.quranPage) {
      loadQuranPage(1, { saveBookmark: false });
    } else {
      refreshQuranPageControls();
    }
    if (state.quranWird && state.quranWird.day_date !== localDayStr()) {
      loadQuranWird();
    }
  }

  function syncQuranJumpActive(currentSurah, currentJuz) {
    if (els.quranJumpSurahList) {
      els.quranJumpSurahList.querySelectorAll(".quran-surah-chip").forEach((el) => {
        el.classList.toggle("is-current", Number(el.dataset.surah) === Number(currentSurah));
      });
    }
    if (els.quranJumpJuzList) {
      els.quranJumpJuzList.querySelectorAll(".quran-juz-chip").forEach((el) => {
        el.classList.toggle("is-current", Number(el.dataset.juz) === Number(currentJuz));
      });
    }
  }

  function populateQuranJumps() {
    const surahs = state.surahs || [];
    const needsBuild =
      state.quranJumpsDirty ||
      !els.quranJumpSurahList ||
      !els.quranJumpJuzList ||
      els.quranJumpSurahList.children.length === 0;
    if (needsBuild) {
    if (els.quranJumpSurahList) {
      els.quranJumpSurahList.innerHTML = surahs
        .filter((s) => s.start_page)
        .map(
          (s) =>
            `<button type="button" class="quran-surah-chip" data-page="${s.start_page}" data-surah="${s.number}" title="سورة ${escapeHtml(s.name_ar)} — ${toArabicDigits(s.ayah_count || 0)} آية — صفحة ${toArabicDigits(s.start_page)}"><span class="quran-surah-chip-num">${toArabicDigits(s.number)}</span><span class="quran-surah-chip-main"><span class="quran-surah-chip-name">سورة ${escapeHtml(s.name_ar)}</span><span class="quran-surah-chip-meta">${toArabicDigits(s.ayah_count || 0)} آية • ص ${toArabicDigits(s.start_page)}</span></span></button>`
        )
        .join("");
      if (els.quranJumpSurahCount) {
        els.quranJumpSurahCount.textContent = `${toArabicDigits(surahs.length)} سورة`;
      }
    }
    const juzPages = (state.quranWird && state.quranWird.juz_start_pages) || [];
    if (els.quranJumpJuzList) {
      els.quranJumpJuzList.innerHTML = juzPages
        .map(
          (j) =>
            `<button type="button" class="quran-juz-chip" data-page="${j.page}" data-juz="${j.juz}" title="الجزء ${toArabicDigits(j.juz)} — صفحة ${toArabicDigits(j.page)}"><span>الجزء ${toArabicDigits(j.juz)}</span><small>صفحة ${toArabicDigits(j.page)}</small></button>`
        )
        .join("");
    }
    state.quranJumpsDirty = false;
    }
    if (state.quranPage) {
      syncQuranJumpActive(state.quranPage.start ? state.quranPage.start.surah : 1, state.quranPage.juz || 1);
    }
  }

  function jumpToQuranPage(pageNumber) {
    const total = Number((state.quranWird && state.quranWird.page_count) || 604);
    const page = Math.min(total, Math.max(1, parseInt(pageNumber, 10) || 1));
    closeQuranSheets();
    loadQuranPage(page);
  }

  function renderQuranJumpSearch() {
    if (!els.quranJumpSearchResults || !els.quranJumpBrowse) return;
    const raw = (els.quranJumpSearch.value || "").trim();
    if (!raw) {
      els.quranJumpSearchResults.classList.add("hidden");
      els.quranJumpSearchResults.innerHTML = "";
      els.quranJumpBrowse.classList.remove("hidden");
      return;
    }
    const norm = normalizeQuranSearchText(raw);
    const stripped = norm.replace(/^(سورة|سوره|الجزء|جزء|part)\s+/, "");
    let numeric = parseQuranNumber(raw);
    if (numeric === null) {
      const pageMatch = norm.match(/(?:صفحة|صفحه|page)\s*([0-9٠-٩]+)/);
      if (pageMatch) numeric = parseQuranNumber(pageMatch[1]);
    }
    const total = Number((state.quranWird && state.quranWird.page_count) || 604);
    const items = [];
    if (numeric !== null && numeric >= 1 && numeric <= total) {
      items.push({
        page: numeric,
        title: `الانتقال إلى صفحة ${toArabicDigits(numeric)}`,
        meta: "صفحة",
      });
    }
    const juzPages = (state.quranWird && state.quranWird.juz_start_pages) || [];
    const juzMatch = norm.match(/(?:ال)?جزء\s*([0-9٠-٩]+)/);
    const juzNum = juzMatch
      ? parseQuranNumber(juzMatch[1])
      : numeric !== null && numeric >= 1 && numeric <= 30
        ? numeric
        : null;
    if (juzNum !== null && juzNum >= 1 && juzNum <= 30) {
      const j = juzPages.find((x) => Number(x.juz) === juzNum);
      if (j) {
        items.push({
          page: j.page,
          title: `الجزء ${toArabicDigits(juzNum)}`,
          meta: `صفحة ${toArabicDigits(j.page)}`,
        });
      }
    }
    for (const s of state.surahs || []) {
      if (!s.start_page) continue;
      const nameNorm = normalizeQuranSearchText(s.name_ar);
      const tnameNorm = normalizeQuranSearchText(s.tname || "");
      const enameNorm = String(s.ename || "").toLowerCase();
      const numberMatch = numeric !== null && Number(s.number) === numeric;
      const textMatch =
        stripped &&
        (nameNorm.includes(stripped) ||
          tnameNorm.includes(stripped) ||
          enameNorm.includes(stripped.toLowerCase()));
      if (numberMatch || textMatch) {
        items.push({
          page: s.start_page,
          title: `سورة ${s.name_ar}`,
          meta: `صفحة ${toArabicDigits(s.start_page)} • ${toArabicDigits(s.ayah_count)} آية`,
        });
      }
    }
    const deduped = [];
    const seen = new Set();
    for (const item of items) {
      const key = `${item.page}|${item.title}`;
      if (seen.has(key)) continue;
      seen.add(key);
      deduped.push(item);
    }
    let html = "";
    if (!deduped.length) {
      html = `<p class="quran-search-empty">لا توجد نتائج مطابقة — جرّب اسم سورة أو رقم صفحة (١–٦٠٤).</p>`;
    } else {
      html = deduped
        .slice(0, 40)
        .map(
          (item) =>
            `<button type="button" class="quran-search-result" data-page="${item.page}"><span>${escapeHtml(item.title)}</span><small>${escapeHtml(item.meta)}</small></button>`
        )
        .join("");
    }
    els.quranJumpSearchResults.innerHTML = html;
    els.quranJumpSearchResults.classList.remove("hidden");
    els.quranJumpBrowse.classList.add("hidden");
  }

  function openQuranJumpSheet() {
    populateQuranJumps();
    if (els.quranJumpSearch) els.quranJumpSearch.value = "";
    if (els.quranJumpPageInput && state.quranPage) {
      els.quranJumpPageInput.value = String(state.quranPage.page);
    }
    renderQuranJumpSearch();
    openQuranSheet(els.quranJumpSheet);
    const body = els.quranJumpSheet && els.quranJumpSheet.querySelector(".quran-sheet-body");
    if (body) body.scrollTop = 0;
  }

  function openQuranWirdSheet() {
    refreshQuranDashboard();
    openQuranSheet(els.quranWirdSheet);
    const body = els.quranWirdSheet && els.quranWirdSheet.querySelector(".quran-sheet-body");
    if (body) body.scrollTop = 0;
  }

  async function loadQuranWird() {
    try {
      const day = localDayStr();
      const res = await fetch(`/api/quran/wird?day=${encodeURIComponent(day)}`);
      if (!res.ok) return;
      state.quranWird = await res.json();
      state.quranJumpsDirty = true;
      refreshQuranDashboard();
      refreshHomeQuranCard();
      if (state.quranPage) refreshQuranPageControls();
    } catch (_) {}
  }

  function refreshHomeQuranCard() {
    const w = state.quranWird;
    if (!w) {
      els.homeQuranTitle.textContent = "وردك القرآني اليوم";
      els.homeQuranStreakText.textContent = "سلسلة: ٠ أيام";
      els.homeQuranGoalText.textContent = "٠ / ٥ صفحات";
      els.homeQuranStatus.textContent = "لم يبدأ بعد";
      els.homeQuranStatus.classList.remove("is-done", "is-progress");
      els.homeQuranProgressBar.style.width = "0%";
      els.homeQuranMeta.textContent = "الختمة: ٠٪ • متبقٍ ٦٠٤ صفحة";
      els.homeQuranBookmark.textContent = "الفاتحة ١:١ • صفحة ١ • الجزء ١";
      els.btnHomeQuranContinue.textContent = "افتح المصحف";
      return;
    }
    const today = w.today || {};
    const kh = w.khatmah || {};
    const bm = w.bookmark || {};
    const pagesRead = Number(today.pages_read) || 0;
    const target = Number(today.target_pages) || 5;
    const completed = Boolean(today.completed);

    els.homeQuranStreakText.textContent = `سلسلة: ${formatStreakAr(w.streak_days)}`;
    els.homeQuranTitle.textContent = completed
      ? "أتممت وردك القرآني اليوم ✓"
      : bm.has_bookmark
        ? "وردك القرآني اليوم"
        : "ابدأ وردك القرآني";

    els.homeQuranGoalText.textContent = `${toArabicDigits(pagesRead)} / ${toArabicDigits(target)} صفحة`;
    els.homeQuranStatus.classList.toggle("is-done", completed);
    els.homeQuranStatus.classList.toggle("is-progress", !completed && pagesRead > 0);
    els.homeQuranStatus.textContent = completed
      ? "مكتمل ✓"
      : pagesRead > 0
        ? "قيد القراءة"
        : "لم يبدأ بعد";
    els.homeQuranProgressBar.style.width = `${Math.max(0, Math.min(100, Number(today.progress_percent) || 0))}%`;
    if (kh.completed) {
      els.homeQuranMeta.textContent = `ختمة مكتملة ✓ • ${toArabicDigits(kh.completed_count || 0)} ختمة`;
    } else {
      els.homeQuranMeta.textContent = `الختمة: ${formatQuranPercentAr(kh.percent)} • متبقٍ ${formatPagesAr(kh.remaining_pages)}`;
    }
    els.homeQuranBookmark.textContent = bm.has_bookmark
      ? `موضع التوقف: ${formatQuranBookmarkLabel(bm)}`
      : "لم تحدد موضع توقف — تبدأ من صفحة ١";
    els.btnHomeQuranContinue.textContent = bm.has_bookmark ? "أكمل من حيث توقفت" : "افتح المصحف";
  }

  function refreshQuranDashboard() {
    const w = state.quranWird;
    if (!w) return;
    syncAllNotifications();
    const today = w.today || {};
    const kh = w.khatmah || {};
    const pagesRead = Number(today.pages_read) || 0;
    const target = Number(today.target_pages) || 5;
    const completed = Boolean(today.completed);

    els.quranStreakText.textContent = `سلسلة: ${formatStreakAr(w.streak_days)}`;
    els.quranTodayCount.textContent = `${toArabicDigits(pagesRead)} / ${toArabicDigits(target)}`;
    els.quranTodayLabel.textContent =
      w.settings && w.settings.mode === "khatmah"
        ? "صفحات اليوم (هدف الختمة)"
        : "صفحات اليوم";
    const todayPercent = `${Math.max(0, Math.min(100, Number(today.progress_percent) || 0))}%`;
    els.quranTodayProgressBar.style.width = todayPercent;
    if (els.quranTodayProgressMini) els.quranTodayProgressMini.style.width = todayPercent;
    if (els.quranTodayBarText) {
      els.quranTodayBarText.textContent = `${toArabicDigits(pagesRead)} من ${toArabicDigits(target)} صفحات`;
    }
    if (els.quranTodayBarState) {
      els.quranTodayBarState.textContent = completed ? "مكتمل ✓" : "ورد اليوم";
    }

    els.btnQuranComplete.disabled = completed;
    els.btnQuranComplete.textContent = completed ? "تم إتمام ورد اليوم ✓" : "أكملت ورد اليوم";
    if (completed) {
      els.quranTodayState.textContent = w.streak_days
        ? `أحسنت! ورد اليوم مكتمل — سلسلتك ${formatStreakAr(w.streak_days)}.`
        : "أحسنت! ورد اليوم مكتمل.";
    } else if (pagesRead > 0) {
      els.quranTodayState.textContent = `بقيت ${formatPagesAr(Math.max(0, target - pagesRead))} لإتمام ورد اليوم.`;
    } else {
      els.quranTodayState.textContent = `لم يبدأ ورد اليوم بعد — الهدف ${formatPagesAr(target)}.`;
    }

    els.quranKhatmahCountBadge.textContent = `ختمات مكتملة: ${toArabicDigits(kh.completed_count || 0)}`;
    els.quranKhatmahPercent.textContent = formatQuranPercentAr(kh.percent);
    els.quranKhatmahGoalLabel.textContent = `هدف ${formatStreakAr(kh.goal_days || 30)} • ${formatPagesAr(kh.target_pages || 21)}/يوم`;
    els.quranKhatmahProgressBar.style.width = `${Math.max(0, Math.min(100, Number(kh.percent) || 0))}%`;
    if (kh.completed) {
      els.quranKhatmahMeta.textContent = `أتممت الختمة ✓ — ${toArabicDigits(kh.completed_count || 0)} ختمة مكتملة. ابدأ ختمة جديدة لمتابعة الورد.`;
    } else {
      const pace = Number(kh.daily_pace) || 0;
      const paceText = Number.isInteger(pace) ? String(pace) : pace.toFixed(1);
      els.quranKhatmahMeta.textContent =
        `أنجزت ${formatPagesAr(kh.pages_read)} • متبقٍ ${formatPagesAr(kh.remaining_pages)} • الوتيرة: ${toArabicDigits(paceText)} صفحة/يوم • الإتمام المتوقع: ${formatQuranDateAr(kh.estimated_finish_date)}`;
    }
    els.btnQuranNewKhatmah.classList.toggle("hidden", !kh.completed);
  }

  function updateQuranAyahSelection() {
    const data = state.quranPage;
    if (!data || !els.quranPageSurahs) return;
    const bm = (state.quranWird && state.quranWird.bookmark) || {};
    const bmOnPage = bm.has_bookmark && Number(bm.page) === Number(data.page);
    const selected = state.quranSelectedAyah;
    els.quranPageSurahs.querySelectorAll(".quran-ayah").forEach((el) => {
      const s = Number(el.dataset.surah);
      const a = Number(el.dataset.ayah);
      el.classList.toggle("is-bookmarked", bmOnPage && Number(bm.surah) === s && Number(bm.ayah) === a);
      el.classList.toggle("is-selected", Boolean(selected && selected.surah === s && selected.ayah === a));
    });
  }

  function renderQuranPage() {
    const data = state.quranPage;
    const host = els.quranPageSurahs;
    if (!host) return;
    if (!data) {
      host.innerHTML = "";
      return;
    }
    const bm = (state.quranWird && state.quranWird.bookmark) || {};
    const bmOnPage = bm.has_bookmark && Number(bm.page) === Number(data.page);
    const selected = state.quranSelectedAyah;
    const juzText = data.juz && data.juz_end && Number(data.juz_end) !== Number(data.juz)
      ? `الجزء ${toArabicDigits(data.juz)}–${toArabicDigits(data.juz_end)}`
      : `الجزء ${toArabicDigits(data.juz || 1)}`;
    const pageText = `صفحة ${toArabicDigits(data.page)}`;
    const surahs = data.surahs || [];
    const firstSurahName = surahs.length ? `سورة ${escapeHtml(surahs[0].name_ar)}` : "المصحف";
    let html = `<div class="quran-page-running-head"><span class="running-surah">${firstSurahName}</span><span class="running-meta">${juzText}</span></div>`;
    for (const g of surahs) {
      html += `<section class="quran-surah-block" data-surah="${g.surah}">`;
      if (g.start_ayah === 1) {
        html += `<div class="quran-surah-header"><span class="surah-floral" aria-hidden="true"><svg viewBox="0 0 28 20" fill="none"><path d="M2 10C6 4 12 4 14 10C12 16 6 16 2 10Z" stroke="currentColor" stroke-width="1.2" fill="currentColor" fill-opacity="0.16"/><circle cx="14" cy="10" r="2.2" fill="currentColor"/><path d="M17 10H26" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/></svg></span><span class="quran-surah-name">سورة ${escapeHtml(g.name_ar)}</span><span class="surah-floral surah-floral-flip" aria-hidden="true"><svg viewBox="0 0 28 20" fill="none"><path d="M2 10C6 4 12 4 14 10C12 16 6 16 2 10Z" stroke="currentColor" stroke-width="1.2" fill="currentColor" fill-opacity="0.16"/><circle cx="14" cy="10" r="2.2" fill="currentColor"/><path d="M17 10H26" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/></svg></span></div>`;
        if (g.show_bismillah) {
          html += `<div class="quran-bismillah-wrap"><div class="quran-bismillah">${escapeHtml(g.bismillah || "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ")}</div></div>`;
        }
      }
      html += `<p class="quran-ayat-flow">`;
      for (const a of g.ayat || []) {
        const classes = ["quran-ayah"];
        if (bmOnPage && Number(bm.surah) === a.surah && Number(bm.ayah) === a.ayah) {
          classes.push("is-bookmarked");
        }
        if (selected && selected.surah === a.surah && selected.ayah === a.ayah) {
          classes.push("is-selected");
        }
        html += `<span class="${classes.join(" ")}" data-surah="${a.surah}" data-ayah="${a.ayah}" role="button" tabindex="0" title="سورة ${escapeHtml(g.name_ar)} — الآية ${toArabicDigits(a.ayah)} (اضغط لحفظ موضع التوقف والاستماع)">${escapeHtml(a.text)}${ayahMedallionSvg(a.ayah)}</span> `;
      }
      html += `</p></section>`;
    }
    host.innerHTML = html;
    applyQuranFontSize();
    fitQuranPageNow();
    scheduleQuranFit();
  }

  function refreshQuranPageControls() {
    const data = state.quranPage;
    if (!data) return;
    const total = Number((state.quranWird && state.quranWird.page_count) || data.page_count || 604);
    els.quranPageIndicator.textContent = `صفحة ${toArabicDigits(data.page)} من ${toArabicDigits(total)}`;
    const cartoucheEl = $("quran-page-cartouche-num");
    if (cartoucheEl) cartoucheEl.textContent = toArabicDigits(data.page);
    els.btnQuranPrev.disabled = data.page <= 1;
    els.btnQuranNext.disabled = data.page >= total;
    if (els.quranJumpPageInput) {
      els.quranJumpPageInput.value = String(data.page);
      els.quranJumpPageInput.max = String(total);
    }

    if (data.juz && data.juz_end && Number(data.juz_end) !== Number(data.juz)) {
      els.quranJuzLabel.textContent = `الجزء ${toArabicDigits(data.juz)}–${toArabicDigits(data.juz_end)}`;
    } else {
      els.quranJuzLabel.textContent = `الجزء ${toArabicDigits(data.juz || 1)}`;
    }

    const currentSurah = data.start ? data.start.surah : 1;
    let surahObj = (state.surahs || []).find((s) => Number(s.number) === Number(currentSurah));
    if (!surahObj && data.surahs && data.surahs.length) surahObj = data.surahs[0];
    if (els.quranTopbarTitle) {
      els.quranTopbarTitle.textContent = surahObj ? `سورة ${surahObj.name_ar}` : "المصحف";
    }

    const bm = state.quranWird && state.quranWird.bookmark;
    if (els.quranBookmarkStatus) {
      els.quranBookmarkStatus.textContent = `موضع التوقف: ${formatQuranBookmarkLabel(bm)}`;
    }
    if (els.quranPageRibbon) {
      const bmOnPage = bm && bm.has_bookmark && Number(bm.page) === Number(data.page);
      els.quranPageRibbon.classList.toggle("hidden", !bmOnPage);
      const bmBtn = $("btn-quran-bookmark");
      if (bmBtn) bmBtn.classList.toggle("is-bookmarked", Boolean(bmOnPage));
      if (bmOnPage) {
        const bmName = bm.surah_name_ar || `سورة ${toArabicDigits(bm.surah || 1)}`;
        els.quranPageRibbon.textContent = `العلامة • ${bmName} ${toArabicDigits(bm.surah || 1)}:${toArabicDigits(bm.ayah || 1)}`;
      }
    }
    if (!state.quranJumpsDirty) syncQuranJumpActive(currentSurah, data.juz || 1);

    const todayPages = (state.quranWird && state.quranWird.today && state.quranWird.today.pages) || [];
    const isRead = todayPages.includes(data.page);
    els.btnQuranMarkRead.classList.toggle("btn-primary", !isRead);
    els.btnQuranMarkRead.classList.toggle("btn-ghost", isRead);
    els.btnQuranMarkRead.textContent = isRead
      ? "إلغاء تعليم الصفحة كمقروءة"
      : "علّم الصفحة كمقروءة";
    if (els.quranPageActionNote) {
      els.quranPageActionNote.textContent = isRead
        ? "هذه الصفحة محسوبة ضمن ورد اليوم ✓"
        : "علّم الصفحة لتُحتسب ضمن ورد اليوم وينتقل موضع التوقف للصفحة التالية.";
    }
    if (state.quranPrefetchedFor !== data.page) {
      state.quranPrefetchedFor = data.page;
      prefetchQuranNeighbors(data.page);
    }
  }

  function queueQuranBookmark(payload) {
    const run = async () => {
      const res = await fetch("/api/quran/bookmark", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) return null;
      const saved = await res.json();
      if (saved.wird) {
        state.quranWird = saved.wird;
        refreshQuranDashboard();
        refreshHomeQuranCard();
        if (state.quranPage) {
          refreshQuranPageControls();
          updateQuranAyahSelection();
        }
      }
      return saved;
    };
    const promise = state.quranBookmarkQueue.catch(() => {}).then(run);
    state.quranBookmarkQueue = promise.catch(() => {});
    return promise;
  }

  async function loadQuranPage(pageNumber, { saveBookmark = true } = {}) {
    const w = state.quranWird;
    const total = Number((w && w.page_count) || (state.quranPage && state.quranPage.page_count) || 604);
    const page = Math.min(total, Math.max(1, parseInt(pageNumber, 10) || 1));
    const oldPage = state.quranPage && Number(state.quranPage.page);
    const direction = oldPage ? (page > oldPage ? "next" : page < oldPage ? "prev" : "") : "";
    const requestSeq = ++state.quranPageRequestSeq;
    state.quranPageLoading = true;
    let data;
    try {
      data = await fetchQuranPageData(page);
    } catch (_) {
      if (requestSeq === state.quranPageRequestSeq) state.quranPageLoading = false;
      return;
    }
    if (requestSeq !== state.quranPageRequestSeq) return;
    state.quranPageLoading = false;
    state.quranPage = data;
    state.quranSelectedAyah = null;
    hideAyahTapBar();
    if (els.quranPageSheet) els.quranPageSheet.scrollTop = 0;
    renderQuranPage();
    animateQuranPage(direction);
    refreshQuranPageControls();
    if (saveBookmark && state.quranReadMode !== "free" && data.start) {
      queueQuranBookmark({
        page: data.page,
        surah: data.start.surah,
        ayah: data.start.ayah,
        day: localDayStr(),
      }).catch(() => {});
    }
  }

  async function saveQuranAyahBookmark(surah, ayah) {
    if (!state.quranPage) return;
    state.quranSelectedAyah = { surah, ayah };
    updateQuranAyahSelection();
    try {
      const data = await queueQuranBookmark({
        page: state.quranPage.page,
        surah,
        ayah,
        day: localDayStr(),
      });
      if (!data) return;
      const surahObj = (state.surahs || []).find((s) => Number(s.number) === Number(surah));
      const surahName = surahObj ? surahObj.name_ar : `سورة ${toArabicDigits(surah)}`;
      showQuranToast(`تم حفظ موضع التوقف عند ${surahName} ${toArabicDigits(surah)}:${toArabicDigits(ayah)} ✓`);
    } catch (_) {}
  }

  async function toggleCurrentQuranPageRead() {
    if (!state.quranPage) return;
    const page = state.quranPage.page;
    const total = Number((state.quranWird && state.quranWird.page_count) || state.quranPage.page_count || 604);
    const todayPages = (state.quranWird && state.quranWird.today && state.quranWird.today.pages) || [];
    const wasRead = todayPages.includes(page);
    try {
      await state.quranBookmarkQueue.catch(() => {});
      const res = await fetch("/api/quran/read", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ page, day: localDayStr(), read: !wasRead }),
      });
      if (!res.ok) return;
      state.quranWird = await res.json();
      state.quranJumpsDirty = true;
      refreshQuranDashboard();
      refreshHomeQuranCard();
      refreshQuranPageControls();
      updateQuranAyahSelection();
      if (!wasRead) {
        const bm = state.quranWird.bookmark;
        if (els.quranPageActionNote) {
          els.quranPageActionNote.textContent = bm
            ? `تم تعليم الصفحة ${toArabicDigits(page)} كمقروءة ✓ • موضع التوقف الآن صفحة ${toArabicDigits(bm.page)}`
            : `تم تعليم الصفحة ${toArabicDigits(page)} كمقروءة ✓`;
        }
        showQuranToast(`تم تعليم الصفحة ${toArabicDigits(page)} كمقروءة ✓`);
        if (page < total) {
          await loadQuranPage(page + 1, { saveBookmark: false });
        }
      } else {
        showQuranToast(`تم إلغاء تعليم الصفحة ${toArabicDigits(page)}`);
      }
    } catch (_) {}
  }

  async function completeQuranToday() {
    try {
      const res = await fetch("/api/quran/complete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ day: localDayStr() }),
      });
      if (!res.ok) return;
      state.quranWird = await res.json();
      state.quranJumpsDirty = true;
      refreshQuranDashboard();
      refreshHomeQuranCard();
      if (state.quranPage) refreshQuranPageControls();
    } catch (_) {}
  }

  async function startNewQuranKhatmah() {
    try {
      const res = await fetch("/api/quran/khatmah/new", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          day: localDayStr(),
          goal_days: state.settings.quran_khatmah_days || 30,
        }),
      });
      if (!res.ok) return;
      state.quranWird = await res.json();
      state.quranJumpsDirty = true;
      refreshQuranDashboard();
      refreshHomeQuranCard();
      if (state.quranPage) loadQuranPage(1, { saveBookmark: false });
    } catch (_) {}
  }

  els.btnQuranComplete.addEventListener("click", () => completeQuranToday());
  els.btnQuranNewKhatmah.addEventListener("click", () => startNewQuranKhatmah());
  els.btnQuranMarkRead.addEventListener("click", () => toggleCurrentQuranPageRead());
  els.btnQuranFontDec.addEventListener("click", () => changeQuranFontSize(-0.15));
  els.btnQuranFontInc.addEventListener("click", () => changeQuranFontSize(0.15));
  els.btnQuranPrev.addEventListener("click", () => goQuranPrevPage());
  els.btnQuranNext.addEventListener("click", () => goQuranNextPage());
  if (els.btnQuranJumpOpen) {
    els.btnQuranJumpOpen.addEventListener("click", () => openQuranJumpSheet());
  }
  if (els.quranTopbarTitle) {
    els.quranTopbarTitle.setAttribute("role", "button");
    els.quranTopbarTitle.setAttribute("tabindex", "0");
    els.quranTopbarTitle.setAttribute("aria-haspopup", "dialog");
    els.quranTopbarTitle.setAttribute("aria-controls", "quran-jump-sheet");
    els.quranTopbarTitle.title = "اختر السورة (١١٤ سورة)";
    els.quranTopbarTitle.addEventListener("click", () => openQuranJumpSheet());
    els.quranTopbarTitle.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        openQuranJumpSheet();
      }
    });
  }
  if (els.quranProgressTrigger) {
    els.quranProgressTrigger.addEventListener("click", () => openQuranWirdSheet());
  }
  document.querySelectorAll("[data-quran-sheet-close]").forEach((btn) => {
    btn.addEventListener("click", () => closeQuranSheets());
  });
  [els.quranJumpSheet, els.quranWirdSheet, els.quranNoteSheet, els.quranSavedSheet, els.quranAyahTapBar].forEach((backdrop) => {
    if (!backdrop) return;
    backdrop.addEventListener("click", (ev) => {
      if (ev.target === backdrop) closeQuranSheets();
    });
  });

  if (els.quranJumpSearch) {
    els.quranJumpSearch.addEventListener("input", () => renderQuranJumpSearch());
    els.quranJumpSearch.addEventListener("keyup", () => renderQuranJumpSearch());
    els.quranJumpSearch.addEventListener("compositionupdate", () => renderQuranJumpSearch());
    els.quranJumpSearch.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter") return;
      ev.preventDefault();
      const first = els.quranJumpSearchResults && els.quranJumpSearchResults.querySelector(".quran-search-result");
      if (first && first.dataset.page) jumpToQuranPage(first.dataset.page);
    });
  }
  if (els.quranJumpSearchResults) {
    els.quranJumpSearchResults.addEventListener("click", (ev) => {
      const item = ev.target.closest && ev.target.closest(".quran-search-result");
      if (item && item.dataset.page) jumpToQuranPage(item.dataset.page);
    });
  }
  if (els.quranJumpSurahList) {
    els.quranJumpSurahList.addEventListener("click", (ev) => {
      const item = ev.target.closest && ev.target.closest(".quran-surah-chip");
      if (item && item.dataset.page) jumpToQuranPage(item.dataset.page);
    });
  }
  if (els.quranJumpJuzList) {
    els.quranJumpJuzList.addEventListener("click", (ev) => {
      const item = ev.target.closest && ev.target.closest(".quran-juz-chip");
      if (item && item.dataset.page) jumpToQuranPage(item.dataset.page);
    });
  }
  if (els.btnQuranJumpPage) {
    els.btnQuranJumpPage.addEventListener("click", () => {
      const value = parseQuranNumber(els.quranJumpPageInput.value);
      if (value !== null) jumpToQuranPage(value);
    });
  }
  if (els.quranJumpPageInput) {
    els.quranJumpPageInput.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        if (els.btnQuranJumpPage) els.btnQuranJumpPage.click();
      }
    });
  }

  els.quranPageSurahs.addEventListener("click", (ev) => {
    const ayahEl = ev.target.closest && ev.target.closest(".quran-ayah");
    if (!ayahEl) return;
    const surah = parseInt(ayahEl.dataset.surah, 10);
    const ayah = parseInt(ayahEl.dataset.ayah, 10);
    if (Number.isFinite(surah) && Number.isFinite(ayah)) {
      saveQuranAyahBookmark(surah, ayah);
      showAyahTapBar(surah, ayah);
    }
  });

  // ---------- Ayah quick actions, notes, favorites & «المحفوظة» ----------
  let ayahTapSelection = { surah: null, ayah: null };

  function surahNameByNum(num) {
    const found = (state.surahs || []).find((s) => Number(s.number) === Number(num));
    if (found) return found.name_ar;
    for (const g of (state.quranPage && state.quranPage.surahs) || []) {
      if (Number(g.surah) === Number(num)) return g.name_ar;
    }
    return `سورة ${toArabicDigits(num)}`;
  }

  function findAyahText(surah, ayah) {
    const page = state.quranPage;
    if (page && Array.isArray(page.surahs)) {
      for (const g of page.surahs) {
        for (const a of g.ayat || []) {
          if (Number(a.surah) === Number(surah) && Number(a.ayah) === Number(ayah)) return a.text || "";
        }
      }
    }
    const fav = (state.quranSaved.favorites || []).find(
      (x) => Number(x.surah) === Number(surah) && Number(x.ayah) === Number(ayah)
    );
    if (fav && fav.ayah_text) return fav.ayah_text;
    const note = (state.quranSaved.notes || []).find(
      (x) => Number(x.surah) === Number(surah) && Number(x.ayah) === Number(ayah)
    );
    return (note && note.ayah_text) || "";
  }

  function findSavedNote(surah, ayah) {
    return (state.quranSaved.notes || []).find(
      (x) => Number(x.surah) === Number(surah) && Number(x.ayah) === Number(ayah)
    ) || null;
  }

  function findSavedFavorite(surah, ayah) {
    return (state.quranSaved.favorites || []).some(
      (x) => Number(x.surah) === Number(surah) && Number(x.ayah) === Number(ayah)
    );
  }

  function refreshAyahFavoriteButton() {
    if (!els.btnAyahFavorite) return;
    const sel = ayahTapSelection;
    const isFav = sel.surah && sel.ayah ? findSavedFavorite(sel.surah, sel.ayah) : false;
    els.btnAyahFavorite.setAttribute("aria-pressed", isFav ? "true" : "false");
    els.btnAyahFavorite.textContent = isFav ? "★ في المحفوظة" : "☆ المحفوظة";
  }

  async function loadQuranSaved() {
    try {
      const res = await fetch("/api/quran/saved");
      if (!res.ok) return;
      const data = await res.json();
      state.quranSaved = {
        favorites: Array.isArray(data.favorites) ? data.favorites : [],
        notes: Array.isArray(data.notes) ? data.notes : [],
      };
      refreshAyahFavoriteButton();
      if (els.quranSavedSheet && !els.quranSavedSheet.classList.contains("hidden")) {
        renderQuranSaved();
      }
    } catch (_) {}
  }

  function showAyahTapBar(surah, ayah) {
    ayahTapSelection = { surah: Number(surah), ayah: Number(ayah) };
    if (!els.quranAyahTapBar) return;
    const sName = surahNameByNum(surah);
    if (els.quranAyahTapLabel) {
      els.quranAyahTapLabel.textContent = `${sName} • آية ${toArabicDigits(ayah)}`;
    }
    refreshAyahFavoriteButton();
    closeQuranSheets();
    els.quranAyahTapBar.classList.remove("hidden");
    document.body.classList.add("quran-sheet-open");
  }

  function hideAyahTapBar() {
    if (els.quranAyahTapBar) els.quranAyahTapBar.classList.add("hidden");
    if (!anyQuranSheetOpen()) document.body.classList.remove("quran-sheet-open");
  }

  async function toggleAyahFavorite() {
    const sel = ayahTapSelection;
    if (!sel.surah || !sel.ayah) return;
    const willFavorite = !findSavedFavorite(sel.surah, sel.ayah);
    try {
      const res = await fetch("/api/quran/favorite", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ surah: sel.surah, ayah: sel.ayah, favorite: willFavorite }),
      });
      if (!res.ok) return;
      const data = await res.json();
      state.quranSaved = {
        favorites: Array.isArray(data.favorites) ? data.favorites : [],
        notes: Array.isArray(data.notes) ? data.notes : [],
      };
      refreshAyahFavoriteButton();
      showQuranToast(willFavorite ? "تمت إضافة الآية إلى المحفوظة ✓" : "تمت إزالة الآية من المحفوظة");
    } catch (_) {}
  }

  async function openAyahNoteSheet() {
    const sel = ayahTapSelection;
    if (!sel.surah || !sel.ayah || !els.quranNoteSheet) return;
    await loadQuranSaved();
    const existing = findSavedNote(sel.surah, sel.ayah);
    const sName = surahNameByNum(sel.surah);
    if (els.quranNoteRef) {
      els.quranNoteRef.textContent = `سورة ${sName} • آية ${toArabicDigits(sel.ayah)}`;
    }
    if (els.quranNoteAyah) els.quranNoteAyah.textContent = findAyahText(sel.surah, sel.ayah);
    if (els.quranNoteInput) els.quranNoteInput.value = existing ? existing.note || "" : "";
    if (els.btnQuranNoteDelete) els.btnQuranNoteDelete.classList.toggle("hidden", !existing);
    openQuranSheet(els.quranNoteSheet);
    if (els.quranNoteInput) {
      setTimeout(() => {
        try { els.quranNoteInput.focus(); } catch (_) {}
      }, 60);
    }
  }

  async function saveAyahNote() {
    const sel = ayahTapSelection;
    if (!sel.surah || !sel.ayah) return;
    const note = els.quranNoteInput ? els.quranNoteInput.value.trim() : "";
    try {
      const res = await fetch("/api/quran/note", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ surah: sel.surah, ayah: sel.ayah, note }),
      });
      if (!res.ok) return;
      const data = await res.json();
      state.quranSaved = {
        favorites: Array.isArray(data.favorites) ? data.favorites : [],
        notes: Array.isArray(data.notes) ? data.notes : [],
      };
      closeQuranSheets();
      showQuranToast(note ? "تم حفظ الملاحظة ✓" : "تم حذف الملاحظة");
    } catch (_) {}
  }

  async function deleteAyahNote() {
    const sel = ayahTapSelection;
    if (!sel.surah || !sel.ayah) return;
    try {
      const res = await fetch(
        `/api/quran/note/${encodeURIComponent(sel.surah)}/${encodeURIComponent(sel.ayah)}`,
        { method: "DELETE" }
      );
      if (!res.ok) return;
      const data = await res.json();
      state.quranSaved = {
        favorites: Array.isArray(data.favorites) ? data.favorites : [],
        notes: Array.isArray(data.notes) ? data.notes : [],
      };
      closeQuranSheets();
      showQuranToast("تم حذف الملاحظة");
    } catch (_) {}
  }

  function renderQuranSaved() {
    if (!els.quranSavedList) return;
    const tab = state.quranSavedTab === "notes" ? "notes" : "favorites";
    if (els.btnSavedTabFav) {
      els.btnSavedTabFav.classList.toggle("is-active", tab === "favorites");
      els.btnSavedTabFav.setAttribute("aria-selected", tab === "favorites" ? "true" : "false");
    }
    if (els.btnSavedTabNotes) {
      els.btnSavedTabNotes.classList.toggle("is-active", tab === "notes");
      els.btnSavedTabNotes.setAttribute("aria-selected", tab === "notes" ? "true" : "false");
    }
    const items = tab === "notes" ? state.quranSaved.notes || [] : state.quranSaved.favorites || [];
    if (!items.length) {
      els.quranSavedList.innerHTML = `<p class="quran-saved-empty">${
        tab === "notes"
          ? "لا توجد ملاحظات محفوظة بعد — اضغط على آية ثم «ملاحظة»."
          : "لا توجد آيات محفوظة بعد — اضغط على آية ثم «☆ المحفوظة»."
      }</p>`;
      return;
    }
    els.quranSavedList.innerHTML = items
      .map((item) => {
        const ref = `سورة ${escapeHtml(item.surah_name_ar || surahNameByNum(item.surah))} • آية ${toArabicDigits(item.ayah)} • صفحة ${toArabicDigits(item.page || 1)}`;
        const noteHtml =
          tab === "notes" && item.note
            ? `<span class="quran-saved-item-note">${escapeHtml(item.note)}</span>`
            : "";
        return `<button type="button" class="quran-saved-item" data-surah="${item.surah}" data-ayah="${item.ayah}" data-page="${item.page || 1}">
          <span class="quran-saved-item-ref">${ref}</span>
          <span class="quran-saved-item-text">${escapeHtml(item.ayah_text || "")}</span>
          ${noteHtml}
        </button>`;
      })
      .join("");
  }

  async function openQuranSavedSheet() {
    await loadQuranSaved();
    renderQuranSaved();
    openQuranSheet(els.quranSavedSheet);
  }

  async function jumpToSavedAyah(surah, ayah, page) {
    closeQuranSheets();
    hideAyahTapBar();
    const targetPage = parseInt(page, 10) || 1;
    if (!state.quranPage || Number(state.quranPage.page) !== targetPage) {
      await loadQuranPage(targetPage, { saveBookmark: false });
    }
    state.quranSelectedAyah = { surah: Number(surah), ayah: Number(ayah) };
    updateQuranAyahSelection();
    showAyahTapBar(Number(surah), Number(ayah));
    const target = document.querySelector(
      `.quran-ayah[data-surah="${Number(surah)}"][data-ayah="${Number(ayah)}"]`
    );
    if (target) {
      try { target.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (_) {}
    }
  }

  function tasmeeAyah(surah, ayah) {
    closeQuranSheets();
    hideAyahTapBar();
    openReaderWithRange(Number(surah), Number(ayah), Number(ayah));
  }

  async function shareAyah() {
    const sel = ayahTapSelection;
    if (!sel.surah || !sel.ayah) return;
    const sName = surahNameByNum(sel.surah);
    const text = findAyahText(sel.surah, sel.ayah);
    const payload = `${text}\n\n— سورة ${sName} • الآية ${toArabicDigits(sel.ayah)} (${sel.surah}:${sel.ayah})\nمن تطبيق سمّع — مصحف التسميع`;
    if (navigator.share) {
      try {
        await navigator.share({ text: payload });
        hideAyahTapBar();
        return;
      } catch (_) {}
    }
    try {
      await navigator.clipboard.writeText(payload);
      showQuranToast("تم نسخ الآية للمشاركة ✓");
    } catch (_) {}
    hideAyahTapBar();
  }

  if (els.btnAyahTapClose) {
    els.btnAyahTapClose.addEventListener("click", () => hideAyahTapBar());
  }
  if (els.btnAyahBookmark) {
    els.btnAyahBookmark.addEventListener("click", () => {
      if (ayahTapSelection.surah && ayahTapSelection.ayah) {
        saveQuranAyahBookmark(ayahTapSelection.surah, ayahTapSelection.ayah);
      }
    });
  }
  if (els.btnAyahListen) {
    els.btnAyahListen.addEventListener("click", () => {
      if (!ayahTapSelection.surah) return;
      playSheikhAyah(ayahTapSelection.surah, ayahTapSelection.ayah, { continuous: false });
      hideAyahTapBar();
    });
  }
  if (els.btnAyahPlayFrom) {
    els.btnAyahPlayFrom.addEventListener("click", () => {
      if (!ayahTapSelection.surah) return;
      playSheikhAyah(ayahTapSelection.surah, ayahTapSelection.ayah, { continuous: true });
      hideAyahTapBar();
    });
  }
  if (els.btnAyahRepeat) {
    els.btnAyahRepeat.addEventListener("click", () => {
      if (!ayahTapSelection.surah) return;
      playSheikhAyah(ayahTapSelection.surah, ayahTapSelection.ayah, { continuous: false, repeat: 3 });
      hideAyahTapBar();
    });
  }
  if (els.btnAyahTasmee) {
    els.btnAyahTasmee.addEventListener("click", () => {
      if (!ayahTapSelection.surah) return;
      tasmeeAyah(ayahTapSelection.surah, ayahTapSelection.ayah);
    });
  }
  if (els.btnAyahNote) {
    els.btnAyahNote.addEventListener("click", () => openAyahNoteSheet());
  }
  if (els.btnAyahFavorite) {
    els.btnAyahFavorite.addEventListener("click", () => toggleAyahFavorite());
  }
  if (els.btnAyahShare) {
    els.btnAyahShare.addEventListener("click", () => shareAyah());
  }
  if (els.btnQuranNoteSave) {
    els.btnQuranNoteSave.addEventListener("click", () => saveAyahNote());
  }
  if (els.btnQuranNoteDelete) {
    els.btnQuranNoteDelete.addEventListener("click", () => deleteAyahNote());
  }
  if (els.btnSavedTabFav) {
    els.btnSavedTabFav.addEventListener("click", () => {
      state.quranSavedTab = "favorites";
      renderQuranSaved();
    });
  }
  if (els.btnSavedTabNotes) {
    els.btnSavedTabNotes.addEventListener("click", () => {
      state.quranSavedTab = "notes";
      renderQuranSaved();
    });
  }
  if (els.quranSavedList) {
    els.quranSavedList.addEventListener("click", (ev) => {
      const item = ev.target && ev.target.closest && ev.target.closest(".quran-saved-item");
      if (!item) return;
      jumpToSavedAyah(item.dataset.surah, item.dataset.ayah, item.dataset.page);
    });
  }

  // Tap anywhere on mushaf page (outside ayah/buttons) toggles top/bottom bars with smooth fade + auto-hide
  const viewQuranEl = $("view-quran");
  const quranReaderStageEl = $("quran-reader-stage");
  let quranChromeTimer = null;
  function showQuranControlsTemporarily(show) {
    if (!viewQuranEl) return;
    if (quranChromeTimer) {
      clearTimeout(quranChromeTimer);
      quranChromeTimer = null;
    }
    viewQuranEl.classList.toggle("is-controls-visible", Boolean(show));
    fitQuranPageNow();
    scheduleQuranFit();
    if (show) {
      quranChromeTimer = setTimeout(() => {
        const hasOpenSheet = Boolean(document.querySelector(".quran-sheet-backdrop:not(.hidden)"));
        const hasOpenMenu = Boolean(quranMenuPopover && !quranMenuPopover.classList.contains("hidden"));
        if (viewQuranEl && !hasOpenSheet && !hasOpenMenu) {
          viewQuranEl.classList.remove("is-controls-visible");
          fitQuranPageNow();
          scheduleQuranFit();
        }
      }, 4500);
    }
  }
  const quranTapTarget = quranReaderStageEl || els.quranPageSheet;
  if (quranTapTarget) {
    quranTapTarget.addEventListener("click", (ev) => {
      if (ev.target.closest && ev.target.closest(".quran-ayah, button, a, input, select")) return;
      const isVis = viewQuranEl && viewQuranEl.classList.contains("is-controls-visible");
      showQuranControlsTemporarily(!isVis);
    });
  }
  if (viewQuranEl) {
    viewQuranEl.querySelectorAll(".quran-topbar, .quran-bottom-bar, .quran-bottom-nav").forEach((bar) => {
      bar.addEventListener("pointerdown", () => {
        if (viewQuranEl.classList.contains("is-controls-visible")) {
          showQuranControlsTemporarily(true);
        }
      });
    });
  }

  // Topbar bookmark & menu popover + bottom navigation
  const btnQuranBookmark = $("btn-quran-bookmark");
  if (btnQuranBookmark) {
    btnQuranBookmark.addEventListener("click", () => {
      const data = state.quranPage;
      if (!data) return;
      const sel = state.quranSelectedAyah;
      if (sel && Number.isFinite(sel.surah) && Number.isFinite(sel.ayah)) {
        saveQuranAyahBookmark(sel.surah, sel.ayah);
      } else if (data.start && data.start.surah && data.start.ayah) {
        saveQuranAyahBookmark(data.start.surah, data.start.ayah);
      }
    });
  }
  const btnQuranMenu = $("btn-quran-menu");
  const quranMenuPopover = $("quran-menu-popover");
  function closeQuranMenu() {
    if (quranMenuPopover) quranMenuPopover.classList.add("hidden");
    if (btnQuranMenu) btnQuranMenu.setAttribute("aria-expanded", "false");
  }
  if (btnQuranMenu && quranMenuPopover) {
    btnQuranMenu.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const willOpen = quranMenuPopover.classList.contains("hidden");
      quranMenuPopover.classList.toggle("hidden", !willOpen);
      btnQuranMenu.setAttribute("aria-expanded", willOpen ? "true" : "false");
    });
    quranMenuPopover.addEventListener("click", () => closeQuranMenu());
    document.addEventListener("click", (ev) => {
      if (!quranMenuPopover.classList.contains("hidden") && !ev.target.closest(".quran-menu-wrap")) {
        closeQuranMenu();
      }
    });
  }
  const btnQuranMenuWird = $("btn-quran-menu-wird");
  if (btnQuranMenuWird) {
    btnQuranMenuWird.addEventListener("click", () => {
      closeQuranMenu();
      openQuranWirdSheet();
    });
  }
  const btnQnavHome = $("btn-qnav-home");
  if (btnQnavHome) btnQnavHome.addEventListener("click", () => showView("home"));
  const btnQnavMushaf = $("btn-qnav-mushaf");
  if (btnQnavMushaf) btnQnavMushaf.addEventListener("click", () => {
    closeQuranMenu();
    closeQuranSheets();
  });
  const btnQnavSearch = $("btn-qnav-search");
  if (btnQnavSearch) btnQnavSearch.addEventListener("click", () => {
    closeQuranMenu();
    openQuranJumpSheet();
    if (els.quranJumpSearch) setTimeout(() => els.quranJumpSearch.focus(), 60);
  });
  const btnQnavSaved = $("btn-qnav-saved");
  if (btnQnavSaved) btnQnavSaved.addEventListener("click", () => {
    closeQuranMenu();
    openQuranSavedSheet();
  });
  const btnQnavSettings = $("btn-qnav-settings");
  if (btnQnavSettings) btnQnavSettings.addEventListener("click", () => {
    closeQuranMenu();
    showView("settings");
  });
  els.quranPageSurahs.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    const ayahEl = ev.target.closest && ev.target.closest(".quran-ayah");
    if (!ayahEl) return;
    ev.preventDefault();
    const surah = parseInt(ayahEl.dataset.surah, 10);
    const ayah = parseInt(ayahEl.dataset.ayah, 10);
    if (Number.isFinite(surah) && Number.isFinite(ayah)) saveQuranAyahBookmark(surah, ayah);
  });

  // Swipe navigation on the mushaf page (RTL: swipe left = next, swipe right = previous)
  if (els.quranReaderStage) {
    let touchStartX = null;
    let touchStartY = null;
    let touchStartTime = 0;
    let touchActive = false;
    els.quranReaderStage.addEventListener(
      "touchstart",
      (ev) => {
        if (!ev.touches || ev.touches.length !== 1) return;
        if (ev.target.closest && ev.target.closest(".quran-sheet, button")) {
          touchStartX = null;
          return;
        }
        touchStartX = ev.touches[0].clientX;
        touchStartY = ev.touches[0].clientY;
        touchStartTime = Date.now();
        touchActive = true;
        els.quranReaderStage.classList.add("is-touch-active");
      },
      { passive: true }
    );
    els.quranReaderStage.addEventListener(
      "touchend",
      (ev) => {
        if (touchStartX === null || !ev.changedTouches || !ev.changedTouches.length) return;
        const dx = ev.changedTouches[0].clientX - touchStartX;
        const dy = ev.changedTouches[0].clientY - touchStartY;
        const elapsed = Date.now() - touchStartTime;
        touchStartX = null;
        touchStartY = null;
        window.setTimeout(() => els.quranReaderStage.classList.remove("is-touch-active"), 480);
        if (!state.quranPage) return;
        if (Math.abs(dx) < 48 || Math.abs(dx) < Math.abs(dy) * 1.4 || elapsed > 900) return;
        if (dx < 0) goQuranNextPage();
        else goQuranPrevPage();
      },
      { passive: true }
    );
    els.quranReaderStage.addEventListener("touchcancel", () => {
      touchStartX = null;
      touchStartY = null;
      els.quranReaderStage.classList.remove("is-touch-active");
    });
    let hoverTimer = null;
    els.quranReaderStage.addEventListener("mousemove", () => {
      if (!touchActive) return;
      touchActive = false;
      if (hoverTimer) clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => els.quranReaderStage.classList.remove("is-touch-active"), 600);
    });
  }

  // Keyboard navigation for the mushaf view
  document.addEventListener("keydown", (ev) => {
    if (state.currentView !== "quran") return;
    if (anyQuranSheetOpen()) {
      if (ev.key === "Escape") closeQuranSheets();
      return;
    }
    const tag = (ev.target && ev.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (ev.target && ev.target.isContentEditable)) return;
    if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (ev.key === "ArrowLeft" || ev.key === "PageDown") {
      ev.preventDefault();
      goQuranNextPage();
    } else if (ev.key === "ArrowRight" || ev.key === "PageUp") {
      ev.preventDefault();
      goQuranPrevPage();
    }
  });

  // Notification scheduler is unified in syncAllNotifications().

  // ---------- Mistakes («أخطائي») & Drill Mode ----------
  function renderMistakesList(data = state.mistakesData) {
    if (!data) return;
    const groups = data.groups || [];
    if (groups.length === 0) {
      els.mistakesSummary.classList.add("hidden");
      els.btnDrillMistakes.disabled = true;
      els.mistakesList.innerHTML = `<p class="subpage-desc">لا توجد أخطاء مسجلة بعد. ستظهر هنا الكلمات التي تخطئ فيها أو تطلب تلميحاً لها.</p>`;
      return;
    }

    els.btnDrillMistakes.disabled = false;
    els.mistakesSummary.classList.remove("hidden");
    els.mistakesSummary.innerHTML = `
      <div class="strip-item strip-red"><span class="strip-val">${data.total_unique_mistakes}</span><span class="strip-lbl">كلمة تحتاج مراجعة</span></div>
      <div class="strip-item strip-amber"><span class="strip-val">${data.total_occurrences}</span><span class="strip-lbl">إجمالي التكرار</span></div>
      <div class="strip-item strip-green"><span class="strip-val">${data.surahs_count}</span><span class="strip-lbl">سور</span></div>
    `;

    els.mistakesList.innerHTML = "";
    groups.forEach((g) => {
      const card = document.createElement("div");
      card.className = "mistake-group-card";
      const pillsHtml = (g.words || [])
        .map((w) => {
          const isHint = w.error_type === "hinted";
          const typeAr =
            w.error_type === "missing"
              ? "ناقصة"
              : w.error_type === "hinted"
                ? "تلميح"
                : w.last_actual_word
                  ? `سُمِع: ${w.last_actual_word}`
                  : "مُبدَلة";
          return `
            <span class="mistake-pill${isHint ? " is-hinted" : ""}">
              <span class="mistake-pill-word">${escapeHtml(w.expected_word)}</span>
              <span>${escapeHtml(typeAr)}</span>
              <span class="mistake-pill-count">×${w.count}</span>
              <button type="button" class="mistake-pill-del" data-mid="${w.id}" title="حذف">✕</button>
            </span>
          `;
        })
        .join("");

      card.innerHTML = `
        <div class="mistake-group-head">
          <h3>سورة ${escapeHtml(g.surah_name_ar)} — الآية ${toArabicDigits(g.ayah)}</h3>
          <button type="button" class="btn btn-ghost btn-sm btn-drill-one">تدرّب على هذه الآية</button>
        </div>
        ${g.ayah_text ? `<div class="mistake-ayah-text">${escapeHtml(g.ayah_text)}</div>` : ""}
        <div class="mistake-words-row">${pillsHtml}</div>
      `;

      card.querySelector(".btn-drill-one").addEventListener("click", () =>
        startMistakesDrill({ surah: g.surah, ayah: g.ayah })
      );
      card.querySelectorAll(".mistake-pill-del").forEach((delBtn) => {
        delBtn.addEventListener("click", async () => {
          await fetch(`/api/mistakes/${encodeURIComponent(delBtn.getAttribute("data-mid"))}`, { method: "DELETE" });
          loadMistakes();
        });
      });
      els.mistakesList.appendChild(card);
    });
  }

  function renderMistakesData(data) {
    state.mistakesData = data;
    renderMistakesList(data);
  }

  async function loadMistakes() {
    const res = await fetch("/api/mistakes");
    if (res.ok) renderMistakesData(await res.json());
  }

  async function startMistakesDrill(filterTarget = null) {
    const res = await fetch("/api/mistakes/drill");
    if (!res.ok) return;
    let items = (await res.json()).items || [];
    if (filterTarget) {
      const idx = items.findIndex((it) => it.surah === filterTarget.surah && it.target_ayah === filterTarget.ayah);
      if (idx > 0) items = [items[idx], ...items.slice(0, idx), ...items.slice(idx + 1)];
    }
    if (items.length === 0) return;

    state.drillActive = true;
    state.drillItems = items;
    state.drillIndex = 0;
    showView("reader");
    await applyDrillStep();
  }

  async function applyDrillStep() {
    if (!state.drillActive || state.drillIndex >= state.drillItems.length) {
      exitDrillMode();
      return;
    }
    const item = state.drillItems[state.drillIndex];
    state.drillWordOffset = item.start_word_offset || 0;
    els.surahSelect.value = String(item.surah);
    state.currentSurah = item.surah;
    const surah = state.surahs.find((s) => s.number === item.surah);
    if (surah) {
      populateAyahSelect(els.startAyah, surah.ayah_count, item.start_ayah);
      populateAyahSelect(els.endAyah, surah.ayah_count, item.end_ayah);
    }
    await loadSelectedAyat();
    setHiddenMode(true);
    setResultsViewActive(false);

    els.drillBanner.classList.remove("hidden");
    els.drillTitle.textContent = `تدريب أخطائي (${state.drillIndex + 1} من ${state.drillItems.length})`;
    els.drillSubtitle.textContent = `سورة ${item.surah_name_ar} — الآية ${toArabicDigits(item.target_ayah)}`;
    const cueText = item.lead_in_cue || item.context_before || "";
    if (cueText) {
      els.drillCue.textContent = `ابدأ من: «${cueText} ...»`;
      els.drillCue.classList.remove("hidden");
    } else {
      els.drillCue.classList.add("hidden");
    }
  }

  function exitDrillMode() {
    state.drillActive = false;
    state.drillItems = [];
    state.drillIndex = 0;
    state.drillWordOffset = 0;
    els.drillBanner.classList.add("hidden");
    loadSelectedAyat();
  }

  els.btnDrillMistakes.addEventListener("click", () => startMistakesDrill(null));
  els.btnDrillNext.addEventListener("click", () => {
    state.drillIndex += 1;
    applyDrillStep();
  });
  els.btnDrillExit.addEventListener("click", exitDrillMode);
  els.btnClearMistakes.addEventListener("click", async () => {
    await fetch("/api/mistakes", { method: "DELETE" });
    loadMistakes();
  });

  // ---------- History ----------
  function renderHistoryList(sessions) {
    state.recentHistory = sessions || [];
    if (!sessions || sessions.length === 0) {
      els.historyList.innerHTML = `<p class="subpage-desc">لا توجد محاولات مسجلة بعد.</p>`;
      return;
    }
    els.historyList.innerHTML = "";
    for (const s of sessions) {
      const div = document.createElement("div");
      div.className = "history-item";
      const pillClass = s.score < 70 ? "low" : s.score < 90 ? "mid" : "";
      const range =
        s.start_ayah === s.end_ayah
          ? `الآية ${toArabicDigits(s.start_ayah)}`
          : `الآيات ${toArabicDigits(s.start_ayah)} – ${toArabicDigits(s.end_ayah)}`;
      const dateStr = new Date(s.created_at).toLocaleString("ar-EG", { dateStyle: "medium", timeStyle: "short" });
      div.innerHTML = `
        <div class="history-info">
          <h3>سورة ${escapeHtml(s.surah_name_ar)} (${range})</h3>
          <div class="history-meta">${escapeHtml(dateStr)} • صحيح: ${s.correct_count} | ناقص: ${s.missing_count} | مُبدَل: ${s.substituted_count} | زائد: ${s.extra_count}</div>
        </div>
        <div class="history-actions">
          <span class="score-pill ${pillClass}">${s.score} / 100</span>
          <button class="btn btn-ghost btn-sm btn-view-session" type="button">عرض</button>
          <button class="btn btn-ghost-danger btn-sm btn-del-session" type="button">حذف</button>
        </div>
      `;
      div.querySelector(".btn-view-session").addEventListener("click", async () => {
        const r = await fetch(`/api/history/${s.id}`);
        if (r.ok) {
          const detail = await r.json();
          const resData = detail.result;
          const rep = resData.report;
          els.topbarSurahName.textContent = `سورة ${resData.surah_name_ar}`;
          els.topbarAyahRange.textContent =
            rep.start_ayah === rep.end_ayah
              ? toArabicDigits(rep.start_ayah)
              : `${toArabicDigits(rep.start_ayah)}–${toArabicDigits(rep.end_ayah)}`;
          showView("reader");
          renderReport(resData);
        }
      });
      div.querySelector(".btn-del-session").addEventListener("click", async () => {
        await fetch(`/api/history/${s.id}`, { method: "DELETE" });
        loadHistory();
      });
      els.historyList.appendChild(div);
    }
  }

  async function loadHistory() {
    const res = await fetch("/api/history");
    if (res.ok) renderHistoryList((await res.json()).sessions || []);
  }

  els.btnClearHistory.addEventListener("click", async () => {
    await fetch("/api/history", { method: "DELETE" });
    loadHistory();
  });

  function finalizeBoot() {
    state.bootDone = true;
    setupNotificationActions();
    syncAllNotifications();
    refreshNotifPermissionUI();
    refreshNotifDiagnostics();
    const pending = state.pendingNotifAction;
    state.pendingNotifAction = null;
    if (pending) {
      handleNotificationAction(pending);
    } else if (window.location.hash === "#salawat") {
      openSalawatView();
    } else if (window.location.hash === "#settings") {
      showView("settings");
    }
  }

  // Remove any credentials/state left by the retired online mode.
  function cleanupLegacyOnlineStorage() {
    try {
      localStorage.removeItem("tasmee3_groq_api_key");
      localStorage.removeItem("tasmee3_online_usage_v1");
    } catch (_) {}
  }

  // ---------- Boot ----------
  async function boot() {
    cleanupLegacyOnlineStorage();
    setupNotificationActions();
    initTheme();
    initQuranFontSize();
    try {
      const savedLive = localStorage.getItem("tasmee3_live_mode");
      if (savedLive === "0") state.liveMode = false;
      else state.liveMode = true;
    } catch (_) {}
    els.liveModeToggle.checked = state.liveMode;

    const bootData = window.__TASMEE3_BOOT__ || null;
    if (bootData) {
      state.surahs = bootData.surahs || [];
      populateSurahSelect();
      if (bootData.settings) applySettingsToUI(bootData.settings);
      if (bootData.model_status) applyModelStatus(bootData.model_status);
      if (bootData.history) state.recentHistory = bootData.history || [];
      if (bootData.mistakes) state.mistakesData = bootData.mistakes;
      if (bootData.adhkar) applyAdhkarCategories(bootData.adhkar, { renderGrid: false });

      if (bootData.quran_wird) {
        state.quranWird = bootData.quran_wird;
        state.quranJumpsDirty = true;
        refreshQuranDashboard();
        refreshHomeQuranCard();
      }
      if (bootData.initial_quran_page_data) {
        state.quranPage = bootData.initial_quran_page_data;
        state.quranPageCache.set(Number(bootData.initial_quran_page_data.page), bootData.initial_quran_page_data);
        state.quranSelectedAyah = null;
        renderQuranPage();
        refreshQuranPageControls();
      } else if (bootData.initial_view === "quran") {
        loadQuranPage(
          bootData.initial_quran_page ||
            (state.quranWird && state.quranWird.bookmark && state.quranWird.bookmark.page) ||
            1,
          { saveBookmark: false }
        );
      }

      if (bootData.initial_ayat) {
        const sObj = state.surahs.find((s) => s.number === bootData.initial_ayat.surah);
        if (sObj) {
          els.surahSelect.value = String(sObj.number);
          populateAyahSelect(els.startAyah, sObj.ayah_count, bootData.initial_ayat.start_ayah);
          populateAyahSelect(els.endAyah, sObj.ayah_count, bootData.initial_ayat.end_ayah);
        }
        renderSelectedAyatData(bootData.initial_ayat);
      }

      const params = new URLSearchParams(window.location.search);
      const hiddenParam = params.get("hidden");
      if (hiddenParam === "0") setHiddenMode(false);
      else if (hiddenParam === "1") setHiddenMode(true);
      else setHiddenMode(Boolean(state.settings.hide_text_default));

      const adhkarIdxParam = params.get("adhkar_index");
      const parsedAdhkarIdx = adhkarIdxParam != null && adhkarIdxParam !== "" ? Number(adhkarIdxParam) : null;
      if (bootData.initial_adhkar_detail) {
        applyAdhkarDetailPayload(bootData.initial_adhkar_detail, { overrideIndex: parsedAdhkarIdx });
      } else {
        setAdhkarSubView("categories");
      }

      showView(bootData.initial_view || "home", { pushPrev: false });

      if (bootData.session && bootData.session.result) {
        setHiddenMode(false);
        renderReport(bootData.session.result);
      } else if (bootData.live_session && bootData.live_session.state) {
        state.liveSessionId = bootData.live_session.live_session_id;
        setHiddenMode(true);
        renderLiveState(bootData.live_session.state);
        els.recordTimer.textContent = "00:14";
      }
      refreshHomeCards();
      // Sync with browser local date if different from server boot date
      if (!bootData.adhkar || bootData.adhkar.day_date !== localDayStr()) {
        loadAdhkarCategories();
      }
      if (!bootData.quran_wird || bootData.quran_wird.day_date !== localDayStr()) {
        loadQuranWird();
      }
      finalizeBoot();
      prefetchBootResources();
      return;
    }

    // Fallback fetch path
    const [sRes, setRes, mRes, hRes, mistRes, adhRes, qurRes] = await Promise.all([
      fetch("/api/surahs"),
      fetch("/api/settings"),
      fetch("/api/model/status"),
      fetch("/api/history"),
      fetch("/api/mistakes"),
      fetch(`/api/adhkar/categories?day=${encodeURIComponent(localDayStr())}`),
      fetch(`/api/quran/wird?day=${encodeURIComponent(localDayStr())}`),
    ]);
    if (sRes.ok) {
      state.surahs = (await sRes.json()).surahs || [];
      populateSurahSelect();
    }
    if (setRes.ok) applySettingsToUI(await setRes.json());
    if (mRes.ok) applyModelStatus(await mRes.json());
    if (hRes.ok) state.recentHistory = (await hRes.json()).sessions || [];
    if (mistRes.ok) state.mistakesData = await mistRes.json();
    if (adhRes.ok) applyAdhkarCategories(await adhRes.json(), { renderGrid: false });
    if (qurRes.ok) {
      state.quranWird = await qurRes.json();
      state.quranJumpsDirty = true;
      refreshQuranDashboard();
      refreshHomeQuranCard();
    }
    const fatiha = state.surahs[0];
    if (fatiha) {
      populateAyahSelect(els.startAyah, fatiha.ayah_count, 1);
      populateAyahSelect(els.endAyah, fatiha.ayah_count, fatiha.ayah_count);
    }
    await loadSelectedAyat();
    setHiddenMode(state.settings.hide_text_default);
    showView("home", { pushPrev: false });
    refreshHomeCards();
    finalizeBoot();
    prefetchBootResources();
  }

  function prefetchBootResources() {
    try {
      loadQuranSaved();
      const bookmarkPage = Number(
        (state.quranWird && state.quranWird.bookmark && state.quranWird.bookmark.page) || 1
      );
      if (bookmarkPage >= 1 && (!state.quranPage || Number(state.quranPage.page) !== bookmarkPage)) {
        fetchQuranPageData(bookmarkPage).catch(() => {});
      }
      const day = state.adhkarLoadedDay || localDayStr();
      if (day === localDayStr() && state.adhkarCategories.length) {
        const firstId = state.adhkarCategories[0] && state.adhkarCategories[0].id;
        if (firstId) prefetchAdhkarCategory(firstId, day);
        if (state.adhkarCategories.some((c) => c.id === "morning")) {
          prefetchAdhkarCategory("morning", day);
        }
      }
    } catch (_) {}
  }

  // ---------- Listen to the Sheikh (On-demand Streaming + LRU Cache + MediaSession) ----------
  const sheikhAudio = new Audio();
  sheikhAudio.preload = "none";
  const sheikhState = {
    surah: 1,
    ayah: 1,
    continuous: false,
    repeatTarget: 1, // 0 = infinite loop
    repeatDone: 0,
    speed: 1.0,
    active: false,
  };

  let recitersCatalog = [
    { id: "alafasy", name_ar: "مشاري راشد العفاسي", style_ar: "مرتل" },
    { id: "husary", name_ar: "محمود خليل الحصري", style_ar: "مرتل" },
    { id: "minshawy", name_ar: "محمد صديق المنشاوي", style_ar: "مرتل" },
    { id: "abdulbasit", name_ar: "عبد الباسط عبد الصمد", style_ar: "مرتل" },
    { id: "ghamdi", name_ar: "سعد الغامدي", style_ar: "مرتل" },
    { id: "shuraim", name_ar: "سعود الشريم", style_ar: "مرتل" },
    { id: "muaiqly", name_ar: "ماهر المعيقلي", style_ar: "مرتل" },
    { id: "juhani", name_ar: "عبد الله عواد الجهني", style_ar: "مرتل" },
    { id: "sudais", name_ar: "عبد الرحمن السديس", style_ar: "مرتل" },
    { id: "dussary", name_ar: "ياسر الدوسري", style_ar: "مرتل" },
    { id: "qatami", name_ar: "ناصر القطامي", style_ar: "مرتل" },
    { id: "ayyoub", name_ar: "محمد أيوب", style_ar: "مرتل" },
    { id: "shatri", name_ar: "أبو بكر الشاطري", style_ar: "مرتل" },
    { id: "rifai", name_ar: "هاني الرفاعي", style_ar: "مرتل" },
    { id: "hudhaify", name_ar: "علي الحذيفي", style_ar: "مرتل" },
    { id: "ajamy", name_ar: "أحمد بن علي العجمي", style_ar: "مرتل" },
  ];
  const previewAudio = new Audio();
  let previewObjectUrl = null;
  let sheikhObjectUrl = null;
  let playerAutoHideTimer = null;

  function reciterNameAr(id) {
    const found = recitersCatalog.find((r) => r.id === id);
    return found ? found.name_ar : "مشاري راشد العفاسي";
  }

  function bumpPlayerVisibility() {
    if (!els.sheikhPlayerBar || !sheikhState.active) return;
    els.sheikhPlayerBar.classList.remove("is-autohidden");
    if (playerAutoHideTimer) clearTimeout(playerAutoHideTimer);
    playerAutoHideTimer = setTimeout(() => {
      if (sheikhState.active && !sheikhAudio.paused && els.sheikhPlayerBar) {
        els.sheikhPlayerBar.classList.add("is-autohidden");
      }
    }, 6500);
  }

  function renderReciterSettingOptions() {
    if (!els.settingReciter) return;
    const cur = (els.settingReciter.value || state.settings.reciter || "alafasy");
    els.settingReciter.innerHTML = recitersCatalog
      .map((r) => `<option value="${escapeHtml(r.id)}">${escapeHtml(r.name_ar)}</option>`)
      .join("");
    els.settingReciter.value = cur;
  }

  async function loadRecitersCatalog() {
    try {
      const res = await fetch("/api/reciters");
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.reciters) && data.reciters.length) {
          recitersCatalog = data.reciters;
        }
      }
    } catch (_) {}
    renderReciterSettingOptions();
    if (els.sheikhReciterLabel) {
      els.sheikhReciterLabel.textContent = reciterNameAr(state.settings.reciter);
    }
  }

  function renderReciterPickerList(query = "") {
    if (!els.reciterPickerList) return;
    const q = String(query || "").trim();
    const cur = state.settings.reciter || "alafasy";
    const items = q
      ? recitersCatalog.filter((r) => r.name_ar.includes(q) || r.id.includes(q.toLowerCase()))
      : recitersCatalog;
    els.reciterPickerList.innerHTML = items
      .map(
        (r) => `
      <div class="reciter-row ${r.id === cur ? "is-active" : ""}" data-reciter-id="${escapeHtml(r.id)}" role="option" aria-selected="${r.id === cur ? "true" : "false"}">
        <div class="reciter-row-main">
          <span class="reciter-row-name">${escapeHtml(r.name_ar)}</span>
          <span class="reciter-row-style">${escapeHtml(r.style_ar || "مرتل")}</span>
        </div>
        <button type="button" class="btn btn-ghost btn-sm btn-preview-reciter" data-reciter-id="${escapeHtml(r.id)}" aria-label="معاينة ${escapeHtml(r.name_ar)}">▶ معاينة</button>
      </div>`
      )
      .join("");
  }

  function openReciterPicker() {
    if (!els.reciterPickerSheet) return;
    if (els.reciterSearchInput) els.reciterSearchInput.value = "";
    renderReciterPickerList("");
    els.reciterPickerSheet.classList.remove("hidden");
  }

  function closeReciterPicker() {
    previewAudio.pause();
    if (els.reciterPickerSheet) els.reciterPickerSheet.classList.add("hidden");
  }

  if (els.btnSheikhReciterPicker) {
    els.btnSheikhReciterPicker.addEventListener("click", () => openReciterPicker());
  }
  if (els.btnCloseReciterSheet) {
    els.btnCloseReciterSheet.addEventListener("click", () => closeReciterPicker());
  }
  if (els.reciterPickerSheet) {
    els.reciterPickerSheet.addEventListener("click", (ev) => {
      if (ev.target === els.reciterPickerSheet) closeReciterPicker();
    });
  }
  if (els.reciterSearchInput) {
    els.reciterSearchInput.addEventListener("input", () => {
      renderReciterPickerList(els.reciterSearchInput.value);
    });
  }
  if (els.reciterPickerList) {
    els.reciterPickerList.addEventListener("click", async (ev) => {
      const previewBtn = ev.target && ev.target.closest && ev.target.closest(".btn-preview-reciter");
      if (previewBtn) {
        ev.stopPropagation();
        const rid = previewBtn.dataset.reciterId;
        try {
          previewAudio.pause();
          const res = await fetch(`/api/listen?surah=1&ayah=1&reciter=${encodeURIComponent(rid)}`, {
            cache: "no-store",
          });
          if (res.ok) {
            const blob = await res.blob();
            if (previewObjectUrl) {
              try { URL.revokeObjectURL(previewObjectUrl); } catch (_) {}
            }
            previewObjectUrl = URL.createObjectURL(blob);
            previewAudio.src = previewObjectUrl;
            await previewAudio.play();
          }
        } catch (_) {}
        return;
      }
      const row = ev.target && ev.target.closest && ev.target.closest(".reciter-row");
      if (!row) return;
      const rid = row.dataset.reciterId;
      if (!rid) return;
      state.settings.reciter = rid;
      if (els.sheikhReciterLabel) els.sheikhReciterLabel.textContent = reciterNameAr(rid);
      if (els.settingReciter) els.settingReciter.value = rid;
      closeReciterPicker();
      try {
        await fetch("/api/settings", {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reciter: rid }),
        });
      } catch (_) {}
      if (sheikhState.active) {
        playSheikhAyah(sheikhState.surah, sheikhState.ayah, { continuous: sheikhState.continuous });
      }
    });
  }

  document.addEventListener("click", () => {
    if (sheikhState.active && els.sheikhPlayerBar && els.sheikhPlayerBar.classList.contains("is-autohidden")) {
      bumpPlayerVisibility();
    }
  });
  loadRecitersCatalog();

  function highlightPlayingAyah(surah, ayah) {
    document.querySelectorAll(".quran-ayah.is-playing").forEach((el) => el.classList.remove("is-playing"));
    if (!surah || !ayah) return;
    const target = document.querySelector(`.quran-ayah[data-surah="${surah}"][data-ayah="${ayah}"]`);
    if (target) {
      target.classList.add("is-playing");
      try {
        target.scrollIntoView({ behavior: "smooth", block: "center" });
      } catch (_) {}
    }
  }

  function updateSheikhMediaSession() {
    if (!("mediaSession" in navigator)) return;
    try {
      const sObj = (state.surahs || []).find((x) => Number(x.number) === Number(sheikhState.surah));
      const sName = sObj ? sObj.name_ar : `سورة ${sheikhState.surah}`;
      navigator.mediaSession.metadata = new MediaMetadata({
        title: `${sName} — آية ${toArabicDigits(sheikhState.ayah)}`,
        artist: reciterNameAr(state.settings.reciter),
        album: "سمّع — Tasmee3",
      });
      navigator.mediaSession.setActionHandler("play", () => sheikhAudio.play().catch(() => {}));
      navigator.mediaSession.setActionHandler("pause", () => sheikhAudio.pause());
      navigator.mediaSession.setActionHandler("stop", () => stopSheikhPlayer());
      navigator.mediaSession.setActionHandler("previoustrack", () => playPrevSheikhAyah());
      navigator.mediaSession.setActionHandler("nexttrack", () => playNextSheikhAyah());
    } catch (_) {}
  }

  function stopSheikhPlayer() {
    sheikhState.active = false;
    sheikhAudio.pause();
    sheikhAudio.removeAttribute("src");
    highlightPlayingAyah(0, 0);
    if (els.sheikhPlayerBar) els.sheikhPlayerBar.classList.add("hidden");
    document.body.classList.remove("has-sheikh-player");
  }

  function playPrevSheikhAyah() {
    let prevSurah = sheikhState.surah;
    let prevAyah = sheikhState.ayah - 1;
    if (prevAyah < 1) {
      if (prevSurah > 1) {
        prevSurah -= 1;
        const prevObj = (state.surahs || []).find((x) => Number(x.number) === prevSurah);
        prevAyah = prevObj ? Number(prevObj.ayah_count) : 1;
      } else {
        prevAyah = 1;
      }
    }
    playSheikhAyah(prevSurah, prevAyah, { continuous: sheikhState.continuous });
  }

  function playNextSheikhAyah() {
    const sObj = (state.surahs || []).find((x) => Number(x.number) === Number(sheikhState.surah));
    const maxAyah = sObj ? Number(sObj.ayah_count) : 7;
    let nextSurah = sheikhState.surah;
    let nextAyah = sheikhState.ayah + 1;
    if (nextAyah > maxAyah) {
      if (nextSurah < 114) {
        nextSurah += 1;
        nextAyah = 1;
      } else {
        stopSheikhPlayer();
        return;
      }
    }
    playSheikhAyah(nextSurah, nextAyah, { continuous: sheikhState.continuous });
  }

  async function playSheikhAyah(surah, ayah, opts = {}) {
    sheikhState.surah = Number(surah) || 1;
    sheikhState.ayah = Number(ayah) || 1;
    if (opts.continuous !== undefined) sheikhState.continuous = Boolean(opts.continuous);
    sheikhState.repeatTarget =
      opts.repeat !== undefined
        ? Number(opts.repeat) || 1
        : els.sheikhRepeatSelect
          ? parseInt(els.sheikhRepeatSelect.value, 10)
          : 1;
    sheikhState.repeatDone = 0;
    sheikhState.speed = els.sheikhSpeedSelect ? parseFloat(els.sheikhSpeedSelect.value) || 1.0 : 1.0;
    sheikhState.active = true;

    const rec = state.settings.reciter || "alafasy";
    const sObj = (state.surahs || []).find((x) => Number(x.number) === sheikhState.surah);
    const sName = sObj ? sObj.name_ar : `سورة ${sheikhState.surah}`;
    if (els.sheikhPlayerBar) els.sheikhPlayerBar.classList.remove("hidden");
    document.body.classList.add("has-sheikh-player");
    if (els.sheikhReciterLabel) els.sheikhReciterLabel.textContent = reciterNameAr(rec);
    bumpPlayerVisibility();
    if (els.sheikhPlayerTitle) {
      els.sheikhPlayerTitle.textContent = `${sName} — آية ${toArabicDigits(sheikhState.ayah)}`;
    }
    if (els.sheikhPlayerStatus) {
      els.sheikhPlayerStatus.textContent = `${reciterNameAr(rec)} • جارٍ التحميل...`;
    }
    if (els.btnSheikhContinuous) {
      els.btnSheikhContinuous.classList.toggle("btn-primary", sheikhState.continuous);
    }
    highlightPlayingAyah(sheikhState.surah, sheikhState.ayah);
    updateSheikhMediaSession();

    const url = `/api/listen?surah=${sheikhState.surah}&ayah=${sheikhState.ayah}&reciter=${encodeURIComponent(rec)}`;
    try {
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) {
        let msg = "يحتاج الاستماع الأول لهذه الآية إلى اتصال بالإنترنت.";
        try {
          const err = await res.json();
          if (err && err.detail) msg = err.detail;
        } catch (_) {}
        if (els.sheikhPlayerStatus) els.sheikhPlayerStatus.textContent = msg;
        return;
      }
      const blob = await res.blob();
      if (sheikhObjectUrl) {
        try { URL.revokeObjectURL(sheikhObjectUrl); } catch (_) {}
      }
      sheikhObjectUrl = URL.createObjectURL(blob);
      sheikhAudio.src = sheikhObjectUrl;
      sheikhAudio.playbackRate = sheikhState.speed;
      await sheikhAudio.play();
      if (els.btnSheikhPlayPause) els.btnSheikhPlayPause.textContent = "⏸";
      if (els.sheikhPlayerStatus) els.sheikhPlayerStatus.textContent = reciterNameAr(rec);
    } catch (_) {
      if (els.sheikhPlayerStatus) {
        els.sheikhPlayerStatus.textContent = "تعذّر تشغيل التلاوة — تحقّق من الاتصال بالإنترنت في المرة الأولى.";
      }
    }
  }

  sheikhAudio.addEventListener("pause", () => {
    if (els.btnSheikhPlayPause) els.btnSheikhPlayPause.textContent = "▶";
    const wf = $("sheikh-waveform");
    if (wf) wf.classList.remove("is-playing");
  });
  sheikhAudio.addEventListener("play", () => {
    if (els.btnSheikhPlayPause) els.btnSheikhPlayPause.textContent = "⏸";
    const wf = $("sheikh-waveform");
    if (wf) wf.classList.add("is-playing");
  });
  sheikhAudio.addEventListener("ended", () => {
    if (!sheikhState.active) return;
    sheikhState.repeatDone += 1;
    if (sheikhState.repeatTarget === 0 || sheikhState.repeatDone < sheikhState.repeatTarget) {
      sheikhAudio.currentTime = 0;
      sheikhAudio.playbackRate = sheikhState.speed;
      sheikhAudio.play().catch(() => {});
      return;
    }
    if (sheikhState.continuous) {
      playNextSheikhAyah();
    } else {
      highlightPlayingAyah(0, 0);
    }
  });

  if (els.btnSheikhPlayPause) {
    els.btnSheikhPlayPause.addEventListener("click", () => {
      if (sheikhAudio.paused) sheikhAudio.play().catch(() => {});
      else sheikhAudio.pause();
    });
  }
  const btnSheikhPrev = $("btn-sheikh-prev");
  if (btnSheikhPrev) {
    btnSheikhPrev.addEventListener("click", () => {
      if (sheikhState.active) playPrevSheikhAyah();
    });
  }
  const btnSheikhNext = $("btn-sheikh-next");
  if (btnSheikhNext) {
    btnSheikhNext.addEventListener("click", () => {
      if (sheikhState.active) playNextSheikhAyah();
    });
  }
  if (els.btnSheikhStop) {
    els.btnSheikhStop.addEventListener("click", () => stopSheikhPlayer());
  }
  if (els.btnSheikhContinuous) {
    els.btnSheikhContinuous.addEventListener("click", () => {
      sheikhState.continuous = !sheikhState.continuous;
      els.btnSheikhContinuous.classList.toggle("btn-primary", sheikhState.continuous);
    });
  }
  if (els.sheikhRepeatSelect) {
    els.sheikhRepeatSelect.addEventListener("change", () => {
      sheikhState.repeatTarget = parseInt(els.sheikhRepeatSelect.value, 10);
      sheikhState.repeatDone = 0;
    });
  }
  if (els.sheikhSpeedSelect) {
    els.sheikhSpeedSelect.addEventListener("change", () => {
      sheikhState.speed = parseFloat(els.sheikhSpeedSelect.value) || 1.0;
      sheikhAudio.playbackRate = sheikhState.speed;
    });
  }

  // Double-click or contextmenu (long-press on mobile) on any Mushaf ayah plays it with Sheikh player
  document.addEventListener("dblclick", (ev) => {
    const ayahEl = ev.target && ev.target.closest && ev.target.closest(".quran-ayah");
    if (!ayahEl) return;
    const s = Number(ayahEl.dataset.surah);
    const a = Number(ayahEl.dataset.ayah);
    if (s && a) playSheikhAyah(s, a, { continuous: false });
  });
  document.addEventListener("contextmenu", (ev) => {
    const ayahEl = ev.target && ev.target.closest && ev.target.closest(".quran-ayah");
    if (!ayahEl) return;
    ev.preventDefault();
    const s = Number(ayahEl.dataset.surah);
    const a = Number(ayahEl.dataset.ayah);
    if (s && a) playSheikhAyah(s, a, { continuous: true });
  });

  // Desktop in-app update check (skipped inside Android mobile wrapper which has its own banner)
  function showDesktopUpdateBanner(info) {
    if (!info || !info.update_available) return;
    if ($("desktop-update-banner")) return;
    const dismissKey = "tasmee3_desktop_dismissed_ver";
    if (localStorage.getItem(dismissKey) === info.latest_version) return;
    const bar = document.createElement("div");
    bar.id = "desktop-update-banner";
    bar.className = "quran-ayah-tap-bar";
    bar.style.bottom = "16px";
    bar.innerHTML =
      `<span class="quran-ayah-tap-label">تحديث جديد v${escapeHtml(info.latest_version)} متاح</span>` +
      `<button id="btn-desktop-update-now" class="btn btn-primary btn-sm" type="button">حدّث الآن</button>` +
      `<button id="btn-desktop-update-close" class="icon-btn" type="button" aria-label="إغلاق">✕</button>`;
    document.body.appendChild(bar);
    const btnNow = $("btn-desktop-update-now");
    const btnClose = $("btn-desktop-update-close");
    if (btnClose) {
      btnClose.addEventListener("click", () => {
        localStorage.setItem(dismissKey, info.latest_version);
        bar.remove();
      });
    }
    if (btnNow) {
      btnNow.addEventListener("click", async () => {
        if (!info.can_auto_update) {
          window.open(info.release_url, "_blank", "noopener");
          return;
        }
        btnNow.disabled = true;
        btnNow.textContent = "جارٍ التحديث...";
        const res = await api("/api/update/apply", { method: "POST" });
        btnNow.textContent = res && res.ok ? "تم التحديث ✓" : "فشل التحديث";
        if (res && res.message) alert(res.message);
      });
    }
  }

  if (window.__TASMEE3_MOBILE__ && els.desktopUpdateBlock) {
    els.desktopUpdateBlock.classList.add("hidden");
  }
  if (!window.__TASMEE3_MOBILE__) {
    if (els.btnDesktopCheckUpdate) {
      els.btnDesktopCheckUpdate.addEventListener("click", async () => {
        const statusEl = els.desktopUpdateStatus;
        if (statusEl) {
          statusEl.classList.remove("hidden");
          statusEl.textContent = "جارٍ التحقق من وجود تحديث...";
        }
        els.btnDesktopCheckUpdate.disabled = true;
        try {
          const info = await api("/api/update/check");
          if (info && info.update_available) {
            if (statusEl) {
              statusEl.textContent = `يوجد تحديث جديد: الإصدار ${info.latest_version} (لديك ${info.current_version}).`;
            }
            try { localStorage.removeItem("tasmee3_desktop_dismissed_ver"); } catch (_) {}
            showDesktopUpdateBanner(info);
          } else if (info && info.error) {
            if (statusEl) statusEl.textContent = info.error;
          } else {
            if (statusEl) {
              statusEl.textContent = `أنت تستخدم أحدث إصدار (${info.current_version}).`;
            }
          }
        } catch (_e) {
          if (statusEl) statusEl.textContent = "تعذر التحقق من التحديثات حالياً. حاول لاحقاً.";
        } finally {
          els.btnDesktopCheckUpdate.disabled = false;
        }
      });
    }

    setTimeout(async () => {
      try {
        const info = await api("/api/update/check");
        if (!info || !info.update_available) return;
        showDesktopUpdateBanner(info);
      } catch (_e) {}
    }, 2500);
  }

  // =========================================================================
  // NEW FEATURES: FRIDAY KAHF, FREE READING, TASBIH, QIBLA, APP-OPEN HADITH
  // =========================================================================
  function initFridayKahfCard() {
    const card = $("home-friday-kahf-card");
    const btn = $("btn-home-friday-kahf");
    if (!card) return;
    const params = new URLSearchParams(window.location.search);
    const isFriday = new Date().getDay() === 5 || params.get("preview_friday") === "1";
    card.classList.toggle("hidden", !isFriday);
    if (btn) {
      btn.addEventListener("click", () => {
        openQuranView({ mode: "free", page: 293 });
      });
    }
  }

  function initQuickHomeAndQuranButtons() {
    const btnFree = $("btn-home-quran-free");
    if (btnFree) {
      btnFree.addEventListener("click", () => {
        const curPage = (state.quranPage && state.quranPage.page) || 1;
        openQuranView({ mode: "free", page: curPage });
      });
    }
    const btnModeWird = $("btn-quran-mode-wird");
    const btnModeFree = $("btn-quran-mode-free");
    const btnReturnWird = $("btn-quran-return-wird");
    if (btnModeWird) btnModeWird.addEventListener("click", () => setQuranReadMode("wird", { jumpToBookmark: true }));
    if (btnModeFree) btnModeFree.addEventListener("click", () => setQuranReadMode("free"));
    if (btnReturnWird) btnReturnWird.addEventListener("click", () => setQuranReadMode("wird", { jumpToBookmark: true }));

    const btnAfterPrayer = $("btn-wird-after-prayer");
    if (btnAfterPrayer) {
      btnAfterPrayer.addEventListener("click", () => {
        Promise.resolve(openAdhkarCategory("after_prayer")).catch(() => {});
      });
    }
    const btnSleep = $("btn-wird-sleep");
    if (btnSleep) {
      btnSleep.addEventListener("click", () => {
        Promise.resolve(openAdhkarCategory("sleep")).catch(() => {});
      });
    }
  }

  function initTasbihFeature() {
    const STORAGE_KEY = "tasmee3_tasbih_v1";
    const btnHome = $("btn-home-tasbih");
    const btnBack = $("btn-back-tasbih");
    const btnReset = $("btn-tasbih-reset");
    const btnTap = $("btn-tasbih-tap");
    const selDhikr = $("tasbih-dhikr-select");
    const selTarget = $("tasbih-target-select");
    const customWrap = $("tasbih-custom-wrap");
    const customInput = $("tasbih-custom-input");
    const phraseEl = $("tasbih-phrase");
    const tapCountEl = $("tasbih-tap-count");
    const progTextEl = $("tasbih-progress-text");
    const progPctEl = $("tasbih-progress-pct");
    const progFillEl = $("tasbih-progress-fill");
    const doneBanner = $("tasbih-done-banner");
    const vibToggle = $("tasbih-vibrate-toggle");
    const soundToggle = $("tasbih-sound-toggle");
    const todayTotalEl = $("tasbih-today-total");
    const lifetimeTotalEl = $("tasbih-lifetime-total");

    const loadTasbih = () => {
      const today = localDayStr();
      const def = {
        dhikr: "سبحان الله",
        customText: "",
        target: 33,
        count: 0,
        todayDate: today,
        todayTotal: 0,
        lifetimeTotal: 0,
        vibrate: true,
        sound: false,
      };
      try {
        const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
        if (!raw || typeof raw !== "object") return def;
        const merged = { ...def, ...raw };
        if (merged.todayDate !== today) {
          merged.todayDate = today;
          merged.todayTotal = 0;
        }
        return merged;
      } catch (_) {
        return def;
      }
    };

    const tState = loadTasbih();
    const saveTasbih = () => {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(tState)); } catch (_) {}
    };

    let audioCtx = null;
    const playSoftTick = () => {
      if (!tState.sound) return;
      try {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return;
        if (!audioCtx) audioCtx = new Ctx();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = "sine";
        osc.frequency.value = 620;
        gain.gain.setValueAtTime(0.06, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.045);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start();
        osc.stop(audioCtx.currentTime + 0.05);
      } catch (_) {}
    };

    const renderTasbih = () => {
      const isCustom = tState.dhikr === "__custom__";
      if (customWrap) customWrap.classList.toggle("hidden", !isCustom);
      const displayPhrase = isCustom ? (tState.customText.trim() || "ذكر مخصص") : tState.dhikr;
      if (phraseEl) phraseEl.textContent = displayPhrase;
      if (tapCountEl) tapCountEl.textContent = toArabicDigits(tState.count);
      const target = Number(tState.target) || 0;
      const pct = target > 0 ? Math.min(100, Math.round((tState.count / target) * 100)) : 0;
      if (progTextEl) {
        progTextEl.textContent = target > 0
          ? `${toArabicDigits(tState.count)} / ${toArabicDigits(target)}`
          : `${toArabicDigits(tState.count)} / ∞`;
      }
      if (progPctEl) progPctEl.textContent = target > 0 ? `${toArabicDigits(pct)}٪` : "مفتوح";
      if (progFillEl) progFillEl.style.width = `${target > 0 ? pct : Math.min(100, (tState.count % 100))}%`;
      const done = target > 0 && tState.count >= target;
      if (doneBanner) doneBanner.classList.toggle("hidden", !done);
      if (btnTap) btnTap.classList.toggle("is-done", done);
      if (todayTotalEl) todayTotalEl.textContent = toArabicDigits(tState.todayTotal);
      if (lifetimeTotalEl) lifetimeTotalEl.textContent = toArabicDigits(tState.lifetimeTotal);
    };

    if (selDhikr) {
      selDhikr.value = tState.dhikr;
      selDhikr.addEventListener("change", () => {
        tState.dhikr = selDhikr.value;
        tState.count = 0;
        saveTasbih();
        renderTasbih();
      });
    }
    if (customInput) {
      customInput.value = tState.customText;
      customInput.addEventListener("input", () => {
        tState.customText = customInput.value;
        saveTasbih();
        renderTasbih();
      });
    }
    if (selTarget) {
      selTarget.value = String(tState.target);
      selTarget.addEventListener("change", () => {
        tState.target = parseInt(selTarget.value, 10) || 0;
        saveTasbih();
        renderTasbih();
      });
    }
    if (vibToggle) {
      vibToggle.checked = Boolean(tState.vibrate);
      vibToggle.addEventListener("change", () => {
        tState.vibrate = vibToggle.checked;
        saveTasbih();
      });
    }
    if (soundToggle) {
      soundToggle.checked = Boolean(tState.sound);
      soundToggle.addEventListener("change", () => {
        tState.sound = soundToggle.checked;
        saveTasbih();
      });
    }
    if (btnTap) {
      btnTap.addEventListener("click", () => {
        const today = localDayStr();
        if (tState.todayDate !== today) {
          tState.todayDate = today;
          tState.todayTotal = 0;
        }
        tState.count += 1;
        tState.todayTotal += 1;
        tState.lifetimeTotal += 1;
        if (tState.vibrate && navigator.vibrate) {
          try { navigator.vibrate(tState.target > 0 && tState.count === tState.target ? [30, 40, 30] : 15); } catch (_) {}
        }
        playSoftTick();
        saveTasbih();
        renderTasbih();
      });
    }
    if (btnReset) {
      btnReset.addEventListener("click", () => {
        tState.count = 0;
        saveTasbih();
        renderTasbih();
      });
    }
    if (btnHome) btnHome.addEventListener("click", () => { renderTasbih(); showView("tasbih"); });
    if (btnBack) btnBack.addEventListener("click", () => showView("home", { pushPrev: false }));
    renderTasbih();
  }

  function initQiblaFeature() {
    const QIBLA_CITIES = {
      cairo: { name: "القاهرة", lat: 30.0444, lng: 31.2357 },
      alexandria: { name: "الإسكندرية", lat: 31.2001, lng: 29.9187 },
      giza: { name: "الجيزة", lat: 30.0131, lng: 31.2089 },
      mansoura: { name: "المنصورة", lat: 31.0409, lng: 31.3785 },
      tanta: { name: "طنطا", lat: 30.7865, lng: 31.0004 },
      aswan: { name: "أسوان", lat: 24.0889, lng: 32.8998 },
      makkah: { name: "مكة المكرمة", lat: 21.3891, lng: 39.8579 },
      madinah: { name: "المدينة المنورة", lat: 24.5247, lng: 39.5692 },
      riyadh: { name: "الرياض", lat: 24.7136, lng: 46.6753 },
      amman: { name: "عمّان", lat: 31.9454, lng: 35.9284 },
      rabat: { name: "الرباط", lat: 34.0209, lng: -6.8416 },
    };
    const KAABA_LAT = 21.4225 * (Math.PI / 180);
    const KAABA_LNG = 39.8262 * (Math.PI / 180);

    const calcQiblaBearing = (latDeg, lngDeg) => {
      const lat = latDeg * (Math.PI / 180);
      const lng = lngDeg * (Math.PI / 180);
      const dLng = KAABA_LNG - lng;
      const y = Math.sin(dLng);
      const x = Math.cos(lat) * Math.tan(KAABA_LAT) - Math.sin(lat) * Math.cos(dLng);
      let deg = (Math.atan2(y, x) * 180) / Math.PI;
      return (deg + 360) % 360;
    };

    const dirLabelAr = (deg) => {
      const dirs = ["شمال", "شمال شرق", "شرق", "جنوب شرق", "جنوب", "جنوب غرب", "غرب", "شمال غرب"];
      return dirs[Math.round(deg / 45) % 8];
    };

    const btnHome = $("btn-home-qibla");
    const btnBack = $("btn-back-qibla");
    const btnSensor = $("btn-qibla-sensor");
    const citySelect = $("qibla-city-select");
    const dialEl = $("qibla-compass-dial");
    const needleEl = $("qibla-needle");
    const bearingEl = $("qibla-bearing-text");
    const statusEl = $("qibla-sensor-status");

    let currentBearing = 136;
    let sensorHandler = null;

    const updateQiblaUI = (heading = null) => {
      const cityKey = (citySelect && citySelect.value) || "cairo";
      const city = QIBLA_CITIES[cityKey] || QIBLA_CITIES.cairo;
      currentBearing = Math.round(calcQiblaBearing(city.lat, city.lng));
      if (bearingEl) {
        bearingEl.textContent = `${toArabicDigits(currentBearing)}° ${dirLabelAr(currentBearing)} (${city.name})`;
      }
      if (heading !== null && Number.isFinite(heading)) {
        if (dialEl) dialEl.style.transform = `rotate(${-heading}deg)`;
        if (needleEl) needleEl.style.transform = `rotate(${currentBearing}deg)`;
      } else {
        if (dialEl) dialEl.style.transform = "rotate(0deg)";
        if (needleEl) needleEl.style.transform = `rotate(${currentBearing}deg)`;
      }
    };

    const stopSensor = () => {
      if (sensorHandler) {
        window.removeEventListener("deviceorientationabsolute", sensorHandler, true);
        window.removeEventListener("deviceorientation", sensorHandler, true);
        sensorHandler = null;
      }
    };
    window.__stopQiblaSensor = stopSensor;

    const startSensor = async () => {
      stopSensor();
      if (typeof DeviceOrientationEvent === "undefined") {
        if (statusEl) statusEl.textContent = "حساس البوصلة غير متوفر على هذا الجهاز — الاتجاه محسوب محلياً بالدرجات.";
        return;
      }
      if (typeof DeviceOrientationEvent.requestPermission === "function") {
        try {
          const perm = await DeviceOrientationEvent.requestPermission();
          if (perm !== "granted") {
            if (statusEl) statusEl.textContent = "لم يتم منح إذن البوصلة — يمكنك الاعتماد على الزاوية المحسوبة محلياً.";
            return;
          }
        } catch (_) {
          if (statusEl) statusEl.textContent = "تعذر طلب إذن البوصلة — الاتجاه محسوب محلياً.";
          return;
        }
      }
      sensorHandler = (ev) => {
        let heading = null;
        if (typeof ev.webkitCompassHeading === "number") {
          heading = ev.webkitCompassHeading;
        } else if (typeof ev.alpha === "number") {
          heading = (360 - ev.alpha) % 360;
        }
        if (heading !== null) {
          updateQiblaUI(heading);
          if (statusEl) statusEl.textContent = "البوصلة الحية مفعّلة — وجّه الهاتف نحو رمز الكعبة 🕋.";
        }
      };
      window.addEventListener("deviceorientationabsolute", sensorHandler, true);
      window.addEventListener("deviceorientation", sensorHandler, true);
      if (statusEl) statusEl.textContent = "تم تفعيل البوصلة — حرّك الهاتف ببطء لتحديد الاتجاه.";
    };

    if (citySelect) {
      citySelect.addEventListener("change", () => updateQiblaUI(null));
    }
    if (btnSensor) btnSensor.addEventListener("click", () => startSensor());
    if (btnHome) {
      btnHome.addEventListener("click", () => {
        updateQiblaUI(null);
        showView("qibla");
      });
    }
    if (btnBack) {
      btnBack.addEventListener("click", () => {
        stopSensor();
        showView("home", { pushPrev: false });
      });
    }
    updateQiblaUI(null);
  }

  function initHadithSplash() {
    const modal = $("hadith-splash-modal");
    if (!modal) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("skip_hadith") === "1") return;

    modal.classList.remove("hidden");
    let dismissed = false;
    let timerId = null;

    const closeModal = () => {
      if (dismissed) return;
      dismissed = true;
      if (timerId) clearTimeout(timerId);
      modal.classList.add("hidden");
    };

    modal.addEventListener("click", closeModal);
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !modal.classList.contains("hidden")) closeModal();
    });

    if (params.get("keep_splash") !== "1") {
      timerId = setTimeout(closeModal, 2600);
    }
  }

  function initHadithsView() {
    const btnHome = $("btn-home-hadiths");
    const btnBack = $("btn-back-hadiths");
    const searchInput = $("hadiths-search-input");
    const catPillsEl = $("hadiths-cat-pills");
    const listEl = $("hadiths-list");
    const countBadge = $("hadiths-count-badge");
    if (!listEl || !catPillsEl) return;

    const CATEGORIES = [
      { id: "all", label: "الكل" },
      { id: "quran", label: "القرآن والذكر" },
      { id: "worship", label: "الصلاة والعبادة" },
      { id: "manners", label: "الأخلاق والبر" },
      { id: "dua", label: "الدعاء والرقائق" },
      { id: "charity", label: "الصدقة والعلم" },
    ];

    const AUTHENTIC_HADITHS = [
      { id: 1, cat: "quran", text: "«خَيْرُكُمْ مَنْ تَعَلَّمَ الْقُرْآنَ وَعَلَّمَهُ»", source: "رواه البخاري (٥٠٢٧)" },
      { id: 2, cat: "quran", text: "«اقْرَءُوا الْقُرْآنَ فَإِنَّهُ يَأْتِي يَوْمَ الْقِيَامَةِ شَفِيعًا لِأَصْحَابِهِ»", source: "رواه مسلم (٨٠٤)" },
      { id: 3, cat: "quran", text: "«الْمَاهِرُ بِالْقُرْآنِ مَعَ السَّفَرَةِ الْكِرَامِ الْبَرَرَةِ، وَالَّذِي يَقْرَأُ الْقُرْآنَ وَيَتَتَعْتَعُ فِيهِ وَهُوَ عَلَيْهِ شَاقٌّ لَهُ أَجْرَانِ»", source: "متفق عليه — البخاري ومسلم" },
      { id: 4, cat: "quran", text: "«كَلِمَتَانِ خَفِيفَتَانِ عَلَى اللِّسَانِ، ثَقِيلَتَانِ فِي الْمِيزَانِ، حَبِيبَتَانِ إِلَى الرَّحْمَنِ: سُبْحَانَ اللَّهِ وَبِحَمْدِهِ، سُبْحَانَ اللَّهِ الْعَظِيمِ»", source: "رواه البخاري (٦٤٠٦) ومسلم (٢٦٩٤)" },
      { id: 5, cat: "quran", text: "«مَثَلُ الَّذِي يَذْكُرُ رَبَّهُ وَالَّذِي لَا يَذْكُرُ رَبَّهُ مَثَلُ الْحَيِّ وَالْمَيِّتِ»", source: "رواه البخاري (٦٤٠٧)" },
      { id: 6, cat: "worship", text: "«مَنْ صَلَّى عَلَيَّ وَاحِدَةً صَلَّى اللَّهُ عَلَيْهِ عَشْرًا»", source: "رواه مسلم (٤٠٨)" },
      { id: 7, cat: "worship", text: "«أَقْرَبُ مَا يَكُونُ الْعَبْدُ مِنْ رَبِّهِ وَهُوَ سَاجِدٌ، فَأَكْثِرُوا الدُّعَاءَ»", source: "رواه مسلم (٤٨٢)" },
      { id: 8, cat: "worship", text: "«الطُّهُورُ شَطْرُ الْإِيمَانِ، وَالْحَمْدُ لِلَّهِ تَمْلَأُ الْمِيزَانَ»", source: "رواه مسلم (٢٢٣)" },
      { id: 9, cat: "worship", text: "«إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ، وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى»", source: "رواه البخاري (١) ومسلم (١٩٠٧)" },
      { id: 10, cat: "manners", text: "«لَا يُؤْمِنُ أَحَدُكُمْ حَتَّى يُحِبَّ لِأَخِيهِ مَا يُحِبُّ لِنَفْسِهِ»", source: "رواه البخاري (١٣) ومسلم (٤٥)" },
      { id: 11, cat: "manners", text: "«مَنْ كَانَ يُؤْمِنُ بِاللَّهِ وَالْيَوْمِ الْآخِرِ فَلْيَقُلْ خَيْرًا أَوْ لِيَصْمُتْ»", source: "رواه البخاري (٦٠١٨) ومسلم (٤٧)" },
      { id: 12, cat: "manners", text: "«تَبَسُّمُكَ فِي وَجْهِ أَخِيكَ لَكَ صَدَقَةٌ»", source: "رواه الترمذي (١٩٥٦) وصححه الألباني" },
      { id: 13, cat: "dua", text: "«دَعْوَةُ الْمَرْءِ الْمُسْلِمِ لِأَخِيهِ بِظَهْرِ الْغَيْبِ مُسْتَجَابَةٌ»", source: "رواه مسلم (٢٧٣٣)" },
      { id: 14, cat: "dua", text: "«مَا أَصَابَ الْمُسْلِمَ مِنْ نَصَبٍ وَلَا وَصَبٍ وَلَا هَمٍّ وَلَا حُزْنٍ وَلَا أَذًى وَلَا غَمٍّ، حَتَّى الشَّوْكَةِ يُشَاكُهَا، إِلَّا كَفَّرَ اللَّهُ بِهَا مِنْ خَطَايَاهُ»", source: "رواه البخاري (٥٦٤١) ومسلم (٢٥٧٣)" },
      { id: 15, cat: "dua", text: "«عَجَبًا لِأَمْرِ الْمُؤْمِنِ، إِنَّ أَمْرَهُ كُلَّهُ خَيْرٌ، وَلَيْسَ ذَاكَ لِأَحَدٍ إِلَّا لِلْمُؤْمِنِ: إِنْ أَصَابَتْهُ سَرَّاءُ شَكَرَ فَكَانَ خَيْرًا لَهُ، وَإِنْ أَصَابَتْهُ ضَرَّاءُ صَبَرَ فَكَانَ خَيْرًا لَهُ»", source: "رواه مسلم (٢٩٩٩)" },
      { id: 16, cat: "charity", text: "«إِذَا مَاتَ الْإِنْسَانُ انْقَطَعَ عَمَلُهُ إِلَّا مِنْ ثَلَاثَةٍ: إِلَّا مِنْ صَدَقَةٍ جَارِيَةٍ، أَوْ عِلْمٍ يُنْتَفَعُ بِهِ، أَوْ وَلَدٍ صَالِحٍ يَدْعُو لَهُ»", source: "رواه مسلم (١٦٣١)" },
      { id: 17, cat: "charity", text: "«مَنْ سَلَكَ طَرِيقًا يَلْتَمِسُ فِيهِ عِلْمًا، سَهَّلَ اللَّهُ لَهُ بِهِ طَرِيقًا إِلَى الْجَنَّةِ»", source: "رواه مسلم (٢٦٩٩)" },
      { id: 18, cat: "charity", text: "«مَا نَقَصَتْ صَدَقَةٌ مِنْ مَالٍ، وَمَا زَادَ اللَّهُ عَبْدًا بِعَفْوٍ إِلَّا عِزًّا»", source: "رواه مسلم (٢٥٨٨)" },
    ];

    const catLabelMap = Object.fromEntries(CATEGORIES.map((c) => [c.id, c.label]));
    let activeCat = "all";

    const renderPills = () => {
      catPillsEl.innerHTML = CATEGORIES.map(
        (c) => `<button type="button" class="hadith-cat-pill${c.id === activeCat ? " is-active" : ""}" role="tab" aria-selected="${c.id === activeCat}" data-cat="${c.id}">${escapeHtml(c.label)}</button>`
      ).join("");
      catPillsEl.querySelectorAll(".hadith-cat-pill").forEach((btn) => {
        btn.addEventListener("click", () => {
          activeCat = btn.dataset.cat || "all";
          renderPills();
          renderList();
        });
      });
    };

    const copyText = async (txt, btn) => {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(txt);
        }
        const orig = btn.textContent;
        btn.textContent = "تم النسخ ✓";
        setTimeout(() => { btn.textContent = orig; }, 1600);
      } catch (_) {}
    };

    const shareText = async (txt, btn) => {
      if (navigator.share) {
        try {
          await navigator.share({ title: "حديث نبوي شريف — سمّع", text: txt });
          return;
        } catch (_) {}
      }
      await copyText(txt, btn);
    };

    const renderList = () => {
      const q = normalizeSearchAr(searchInput ? searchInput.value : "");
      const filtered = AUTHENTIC_HADITHS.filter((h) => {
        if (activeCat !== "all" && h.cat !== activeCat) return false;
        if (!q) return true;
        return (
          normalizeSearchAr(h.text).includes(q) ||
          normalizeSearchAr(h.source).includes(q) ||
          normalizeSearchAr(catLabelMap[h.cat] || "").includes(q)
        );
      });
      if (countBadge) {
        countBadge.textContent = `${toArabicDigits(filtered.length)} حديثاً`;
      }
      if (!filtered.length) {
        listEl.innerHTML = `<div class="hadiths-empty">لم يُعثر على حديث مطابق للبحث.</div>`;
        return;
      }
      listEl.innerHTML = filtered
        .map(
          (h) => `
          <article class="hadith-card" data-hadith-id="${h.id}">
            <div class="hadith-card-top">
              <span class="hadith-cat-tag">${escapeHtml(catLabelMap[h.cat] || "")}</span>
            </div>
            <blockquote class="hadith-card-text">${escapeHtml(h.text)}</blockquote>
            <p class="hadith-card-source">${escapeHtml(h.source)}</p>
            <div class="hadith-card-actions">
              <button type="button" class="hadith-action-btn btn-hadith-copy" data-id="${h.id}">نسخ</button>
              <button type="button" class="hadith-action-btn btn-hadith-share" data-id="${h.id}">مشاركة</button>
            </div>
          </article>
        `
        )
        .join("");

      listEl.querySelectorAll(".btn-hadith-copy").forEach((btn) => {
        btn.addEventListener("click", () => {
          const item = AUTHENTIC_HADITHS.find((x) => String(x.id) === btn.dataset.id);
          if (item) copyText(`${item.text}\n— ${item.source}`, btn);
        });
      });
      listEl.querySelectorAll(".btn-hadith-share").forEach((btn) => {
        btn.addEventListener("click", () => {
          const item = AUTHENTIC_HADITHS.find((x) => String(x.id) === btn.dataset.id);
          if (item) shareText(`${item.text}\n— ${item.source}`, btn);
        });
      });
    };

    if (searchInput) {
      searchInput.addEventListener("input", renderList);
      searchInput.addEventListener("keyup", renderList);
      searchInput.addEventListener("compositionupdate", renderList);
    }
    if (btnHome) btnHome.addEventListener("click", () => { renderPills(); renderList(); showView("hadiths"); });
    if (btnBack) btnBack.addEventListener("click", () => showView("home", { pushPrev: false }));
    renderPills();
    renderList();
  }

  initFridayKahfCard();
  initQuickHomeAndQuranButtons();
  initTasbihFeature();
  initQiblaFeature();
  initHadithsView();
  initHadithSplash();

  boot().then(() => {
    const params = new URLSearchParams(window.location.search);
    const notifAction = params.get("notif_action");
    const viewParam = params.get("view");
    const searchParam = params.get("search");
    if (notifAction) {
      handleNotificationAction(notifAction);
    } else if (viewParam === "tasbih" || viewParam === "qibla" || viewParam === "hadiths" || viewParam === "settings" || viewParam === "salawat") {
      showView(viewParam);
    }
    if (searchParam && els.homeSurahSearch) {
      els.homeSurahSearch.value = searchParam;
      renderSurahDropdown(searchParam);
    }
  }).catch(() => {});
})();
