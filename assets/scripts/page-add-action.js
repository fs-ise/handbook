<script>
document.addEventListener("DOMContentLoaded", () => {
  const action = document.querySelector("main .page-add-action");
  const title = document.querySelector("#title-block-header .quarto-title h1.title");

  if (!action || !title) return;

  const sourceParagraph = action.closest("p");
  const row = document.createElement("div");
  row.className = "page-title-action-row";
  title.parentElement.insertBefore(row, title);
  row.append(title, action);

  if (sourceParagraph && sourceParagraph.textContent.trim() === "") {
    sourceParagraph.remove();
  }
});
</script>
