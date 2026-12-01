/* Display localization only. State, tool arguments and team codes keep canonical names. */
(function () {
  let labels = {}, descriptions = {}, pattern = null;
  window.setGameLocalization = function (localization) {
    const vi = (localization || {}).vi || {};
    labels = { ...(vi.retired_names || {}), ...(vi.names || {}) };
    descriptions = vi.descriptions || {};
    const names = Object.keys(labels).sort((a, b) => b.length - a.length);
    pattern = names.length ? new RegExp(names.map(n => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g") : null;
  };
  window.gameName = function (name) {
    return window.LANG === "vi" ? (labels[name] || name) : name;
  };
  window.gameText = function (text) {
    return window.LANG === "vi" && pattern ? String(text).replace(pattern, name => labels[name]) : text;
  };
  window.gameDescription = function (entity) {
    return window.LANG === "vi"
      ? (descriptions[entity.apiName] || "Chưa có mô tả tiếng Việt khớp với phiên bản dữ liệu này.")
      : (entity.desc || "");
  };
  window.searchText = function (text) {
    return String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
  };
  window.traitLineText = function (line) {
    if (window.LANG !== "vi") return line;
    return gameText(line)
      .replace(/1个, 未激活\(单卡顺带, 通常可接受\)/g, "1 tướng, chưa kích hoạt (có thể giữ làm tướng bổ trợ)")
      .replace(/未激活\(差(\d+)个到(\d+)档\)/g, "chưa kích hoạt (thiếu $1 để đạt mốc $2)")
      .replace(/激活(\d+)档, 正好/g, "kích hoạt mốc $1, vừa đủ")
      .replace(/激活(\d+)档, 溢出(\d+)个/g, "kích hoạt mốc $1, dư $2")
      .replace(/差(\d+)个到(\d+)档/g, "thiếu $1 để đạt mốc $2")
      .replace(/结论: /g, "Kết luận: ")
      .replace(/所有羁绊都正好落在档位上/g, "Các tộc/hệ đều ở mốc phù hợp")
      .replace(/存在浪费\/未激活羁绊: /g, "Tộc/hệ dư hoặc chưa kích hoạt: ")
      .replace(/需要调整/g, "cần điều chỉnh")
      .replace(/无法识别\(请用官方名重试\): /g, "Không nhận ra (hãy kiểm tra lại tên): ")
      .replace(/说明: /g, "Ghi chú: ");
  };
})();
