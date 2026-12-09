<script>
(() => {
  if (!window.location.pathname.includes("/news/posts/")) return;

  const arrangeNewsPostHeader = () => {
    const titleBlock = document.getElementById("title-block-header");
    const title = titleBlock?.querySelector(".quarto-title");
    const heading = title?.querySelector("h1.title");
    const description = titleBlock?.querySelector(".description");

    if (!titleBlock || !title || !heading || !description || titleBlock.dataset.newsPostLayoutApplied) return;

    const categories = title.querySelector(".quarto-categories");
    const titleMeta = titleBlock.querySelector(".quarto-title-meta");
    const metaRow = document.createElement("div");
    metaRow.className = "news-post-meta";

    if (categories) metaRow.append(categories);
    if (titleMeta) metaRow.append(titleMeta);

    if (metaRow.children.length > 0) {
      heading.insertAdjacentElement("afterend", metaRow);
    }

    const descriptionWrapper = description.parentElement;
    description.classList.add("news-lead");
    titleBlock.insertAdjacentElement("afterend", description);
    descriptionWrapper?.remove();

    titleBlock.dataset.newsPostLayoutApplied = "true";
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", arrangeNewsPostHeader);
  } else {
    arrangeNewsPostHeader();
  }
})();
</script>
