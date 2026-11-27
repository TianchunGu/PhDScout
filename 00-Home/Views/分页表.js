// Dataview custom view: two synchronized controls for each read-only table.
const { headers, rows = [], groups = null, pageSize = 20 } = input;
const totalPages = groups ? groups.length : Math.ceil(rows.length / pageSize);
const totalRows = groups ? groups.reduce((total, group) => total + group.rows.length, 0) : rows.length;
const wrapper = document.createElement("div");
const tableHost = document.createElement("div");
let currentPage = 0;

const createControls = (position) => {
  const container = document.createElement("div");
  const previous = document.createElement("button");
  const next = document.createElement("button");
  const info = document.createElement("span");
  const pageInput = document.createElement("input");
  const go = document.createElement("button");
  const feedback = document.createElement("p");
  previous.textContent = "上一页";
  next.textContent = "下一页";
  go.textContent = "跳转";
  pageInput.type = "number";
  pageInput.min = "1";
  pageInput.max = String(totalPages);
  pageInput.setAttribute("aria-label", position === "顶部" ? "跳转到页码" : "底部跳转到页码");
  container.append(previous, info, next, pageInput, go);
  return { container, previous, next, info, pageInput, go, feedback };
};
const top = createControls("顶部");
const bottom = createControls("底部");
const controls = [top, bottom];
wrapper.append(top.container, top.feedback, tableHost, bottom.container, bottom.feedback);
dv.container.appendChild(wrapper);

const renderPage = (targetPage) => {
  if (targetPage < 0 || targetPage >= totalPages) return;
  try {
    const start = targetPage * pageSize;
    const pageRows = groups ? groups[targetPage].rows : rows.slice(start, start + pageSize);
    const previous = dv.container.lastElementChild;
    dv.table(headers, pageRows);
    const table = dv.container.lastElementChild;
    if (!table || table === previous) throw new Error("未生成表格");
    tableHost.replaceChildren(table);
    currentPage = targetPage;
    for (const control of controls) {
      control.pageInput.value = String(currentPage + 1);
      control.info.textContent = groups
        ? ` ${groups[currentPage].label} · 第 ${currentPage + 1} / ${totalPages} 页，本页 ${pageRows.length} 条，共 ${totalRows} 条 `
        : ` 第 ${currentPage + 1} / ${totalPages} 页，共 ${totalRows} 条（${start + 1}–${start + pageRows.length}） `;
      control.feedback.textContent = "";
    }
  } catch (error) {
    for (const control of controls) control.feedback.textContent = `加载失败：${error.message || error}。请重试。`;
  }
  for (const control of controls) {
    control.previous.disabled = currentPage === 0;
    control.next.disabled = currentPage === totalPages - 1;
  }
};
for (const control of controls) {
  control.previous.addEventListener("click", () => renderPage(currentPage - 1));
  control.next.addEventListener("click", () => renderPage(currentPage + 1));
  const jump = () => {
    const number = Number(control.pageInput.value);
    if (!Number.isInteger(number) || number < 1 || number > totalPages) {
      for (const item of controls) item.feedback.textContent = `请输入 1 到 ${totalPages} 之间的整数页码。`;
      return;
    }
    renderPage(number - 1);
  };
  control.go.addEventListener("click", jump);
  control.pageInput.addEventListener("keydown", (event) => { if (event.key === "Enter") jump(); });
}
renderPage(0);
