/* Lightweight i18n. No key dictionary to keep in sync — text lives at the call site.
 *
 * Dynamic (JS-generated) strings: call T("中文", "English", "Tiếng Việt") anywhere and it
 * returns whichever matches the current language.
 *
 * Static HTML text: give the element data-zh="..." (and optionally
 * data-zh-title / data-zh-ph for title/placeholder attributes) plus the
 * matching data-en-* / data-vi-* attributes; applyStaticI18n() fills in textContent/
 * title/placeholder for the active language once the DOM is ready.
 *
 * Note: this only covers the app's own UI chrome (buttons, labels, tooltips).
 * TFT game data (unit/item/augment names) retains its original Chinese names.
 * The selected language is also sent to the LLM coach with each chat request.
 */
(function () {
  const supported = ["zh", "en", "vi"];
  const browserLang = (navigator.language || "en").toLowerCase().split("-")[0];
  const savedLang = localStorage.getItem("tft_lang");
  window.LANG = supported.includes(savedLang) ? savedLang : (supported.includes(browserLang) ? browserLang : "en");

  window.T = function (zh, en, vi) {
    const text = { zh, en, vi }[window.LANG];
    return text != null ? text : (en != null ? en : zh);
  };

  window.setLang = function (lang) {
    if (!supported.includes(lang) || lang === window.LANG) return;
    localStorage.setItem("tft_lang", lang);
    location.reload();
  };

  window.applyStaticI18n = function () {
    const lang = window.LANG;
    document.documentElement.lang = { zh: "zh-CN", en: "en", vi: "vi" }[lang];
    document.querySelectorAll("[data-en]").forEach((el) => {
      el.textContent = el.getAttribute("data-" + lang) ?? el.getAttribute("data-en");
    });
    document.querySelectorAll("[data-en-title]").forEach((el) => {
      el.title = el.getAttribute("data-" + lang + "-title") ?? el.getAttribute("data-en-title");
    });
    document.querySelectorAll("[data-en-ph]").forEach((el) => {
      el.placeholder = el.getAttribute("data-" + lang + "-ph") ?? el.getAttribute("data-en-ph");
    });
    const select = document.getElementById("lang-select");
    if (select) {
      select.value = lang;
      select.onchange = () => window.setLang(select.value);
    }
  };
})();
document.addEventListener("DOMContentLoaded", window.applyStaticI18n);
