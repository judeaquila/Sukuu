/* LearnSasa community group chat: composer, media, GIFs, emojis, replies, likes, polling. */
(function () {
  "use strict";

  const app = document.getElementById("chat-app");
  if (!app) return;

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const sendUrl = app.dataset.sendUrl;
  const pollUrl = app.dataset.pollUrl;
  const gifsUrl = app.dataset.gifsUrl;

  const chatSection = $("section", app);
  const scrollEl = $("#chat-scroll");
  const messagesEl = $("#chat-messages");
  const emptyEl = $("#chat-empty");
  const errorEl = $("#chat-error");

  const form = $("#chat-form");
  const input = $("#chat-input");
  const fileInput = $("#chat-file");
  const sendBtn = $("#chat-send-btn");
  const sendIcon = $("#chat-send-icon");
  const sendSpinner = $("#chat-send-spinner");
  const attachBtn = $("#chat-attach-btn");
  const gifBtn = $("#chat-gif-btn");
  const emojiBtn = $("#chat-emoji-btn");

  const replyInput = $("#chat-reply-to");
  const gifUrlInput = $("#chat-gif-url");
  const replyPreview = $("#reply-preview");
  const replyAuthor = $("#reply-author");
  const replySnippet = $("#reply-snippet");
  const replyCancel = $("#reply-cancel");
  const attachmentPreview = $("#attachment-preview");
  const attachmentThumb = $("#attachment-thumb");
  const attachmentName = $("#attachment-name");
  const attachmentSize = $("#attachment-size");
  const attachmentClear = $("#attachment-clear");

  const emojiPicker = $("#emoji-picker");
  const emojiSearch = $("#emoji-search");
  const emojiTabs = $("#emoji-tabs");
  const emojiResults = $("#emoji-results");
  const emojiClose = $("#emoji-close");

  const gifPicker = $("#gif-picker");
  const gifSearch = $("#gif-search");
  const gifResults = $("#gif-results");
  const gifProvider = $("#gif-provider");
  const gifClose = $("#gif-close");

  const deleteModal = $("#delete-modal");
  const deleteCancel = $("#delete-cancel");
  const deleteConfirm = $("#delete-confirm");
  const deleteConfirmLabel = $("#delete-confirm-label");
  const deleteConfirmSpinner = $("#delete-confirm-spinner");

  let lastId = Number(app.dataset.lastId || 0) || 0;
  let lastDay = "";
  const initialDays = $$(".chat-day", messagesEl);
  if (initialDays.length) {
    lastDay = initialDays[initialDays.length - 1].dataset.day || "";
  }
  let stickToBottom = true;
  let previewObjectUrl = null;
  let emojiGroup = "smileys";
  let emojiSearchTerm = "";
  let gifLoaded = false;
  let gifSearchTimer = null;
  let gifFetchId = 0;
  let pendingDelete = null;
  let errorTimer = null;
  let polling = false;

  const MAX_FILE_BYTES = 25 * 1024 * 1024;
  const MAX_VIDEO_BYTES = 50 * 1024 * 1024;
  const ALLOWED_EXTENSIONS = new Set([
    "jpg", "jpeg", "png", "gif", "webp",
    "mp4", "webm", "mov", "m4v",
    "mp3", "m4a", "wav", "ogg", "oga", "aac",
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "rtf", "zip",
  ]);
  const VIDEO_EXTENSIONS = new Set(["mp4", "webm", "mov", "m4v"]);

  // ---------------------------------------------------------------------
  // Small UI helpers
  // ---------------------------------------------------------------------
  function showFlex(el) {
    el.classList.remove("hidden");
    el.classList.add("flex");
  }

  function hideFlex(el) {
    el.classList.add("hidden");
    el.classList.remove("flex");
  }

  function showError(message) {
    errorEl.textContent = message;
    showFlex(errorEl);
    window.clearTimeout(errorTimer);
    errorTimer = window.setTimeout(clearError, 6500);
  }

  function clearError() {
    window.clearTimeout(errorTimer);
    errorEl.textContent = "";
    hideFlex(errorEl);
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes)) return "";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  function scrollToBottom(smooth) {
    scrollEl.scrollTo({ top: scrollEl.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  }

  const MAX_TEXTAREA_HEIGHT = 128;

  function autoGrow() {
    input.style.height = "auto";
    // scrollHeight excludes borders while the box is border-box sized, so add
    // them back; otherwise the textarea shows a stray 1-line scrollbar.
    const border = input.offsetHeight - input.clientHeight;
    const needed = input.scrollHeight + border;
    input.style.height = `${Math.min(needed, MAX_TEXTAREA_HEIGHT + border)}px`;
    input.style.overflowY = needed > MAX_TEXTAREA_HEIGHT + border ? "auto" : "hidden";
  }

  function watchMedia(root) {
    $$("img, video", root).forEach((el) => {
      if (el.dataset.chatWatched === "1") return;
      el.dataset.chatWatched = "1";
      const settle = () => {
        if (stickToBottom) scrollToBottom(false);
      };
      el.addEventListener("load", settle);
      el.addEventListener("loadedmetadata", settle);
    });
  }

  function csrfToken() {
    const field = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return field ? field.value : "";
  }

  // ---------------------------------------------------------------------
  // Scrolling & polling
  // ---------------------------------------------------------------------
  scrollEl.addEventListener("scroll", () => {
    stickToBottom = scrollEl.scrollHeight - scrollEl.scrollTop - scrollEl.clientHeight < 100;
  });

  window.requestAnimationFrame(() => scrollToBottom(false));
  window.addEventListener("load", () => scrollToBottom(false));
  watchMedia(scrollEl);

  function cleanupDays() {
    let lastKept = null;
    $$(".chat-day", messagesEl).forEach((day) => {
      const next = day.nextElementSibling;
      if (!next || next.classList.contains("chat-day")) {
        day.remove();
        return;
      }
      lastKept = day;
    });
    lastDay = lastKept ? lastKept.dataset.day || "" : "";
  }

  function appendMessage(item) {
    if (!item || !item.id || document.querySelector(`[data-message-id="${item.id}"]`)) return;
    if (item.day && item.day !== lastDay) {
      const day = document.createElement("div");
      day.className = "chat-day";
      day.dataset.day = item.day;
      const label = document.createElement("span");
      label.textContent = item.day_label || item.day;
      day.appendChild(label);
      messagesEl.appendChild(day);
      lastDay = item.day;
    }
    const template = document.createElement("template");
    template.innerHTML = (item.html || "").trim();
    const node = template.content.firstElementChild;
    if (!node) return;
    node.classList.add("chat-msg-new");
    messagesEl.appendChild(node);
    emptyEl.classList.add("hidden");
    watchMedia(node);
  }

  async function poll() {
    if (polling || document.hidden || !pollUrl) return;
    polling = true;
    try {
      const response = await fetch(`${pollUrl}?after=${encodeURIComponent(lastId)}`, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      const type = response.headers.get("content-type") || "";
      if (!response.ok || !type.includes("application/json")) return;
      const data = await response.json();
      if (!data.ok || !Array.isArray(data.messages) || !data.messages.length) return;
      const nearBottom =
        scrollEl.scrollHeight - scrollEl.scrollTop - scrollEl.clientHeight < 140;
      data.messages.forEach(appendMessage);
      lastId = Math.max(lastId, Number(data.last_id) || lastId);
      if (nearBottom) {
        stickToBottom = true;
        scrollToBottom(false);
      }
    } catch (error) {
      // Polling errors are silent; the next tick retries.
    } finally {
      polling = false;
    }
  }

  window.setInterval(poll, 4000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) poll();
  });

  // ---------------------------------------------------------------------
  // Emoji picker
  // ---------------------------------------------------------------------
  const EMOJI_GROUPS = [
    {
      id: "smileys",
      label: "Smileys",
      emojis: [
        ["😀", "grin happy smile"], ["😃", "smile happy"], ["😄", "laugh happy"], ["😁", "grin teeth"],
        ["😆", "laugh"], ["😅", "sweat smile"], ["🤣", "rofl rolling laugh"], ["😂", "laugh cry tears funny lol"],
        ["🙂", "slight smile"], ["😉", "wink"], ["😊", "blush happy"], ["😇", "angel"],
        ["🥰", "love hearts"], ["😍", "heart eyes love"], ["🤩", "starstruck wow"], ["😘", "kiss"],
        ["😋", "yum tasty"], ["😜", "wink tongue"], ["🤪", "crazy silly"], ["🤗", "hug"],
        ["🤭", "oops giggle"], ["🤫", "shh quiet"], ["🤔", "think hmm"], ["🤨", "raised eyebrow"],
        ["😐", "neutral"], ["😑", "expressionless"], ["😶", "speechless"], ["😏", "smirk"],
        ["😒", "unamused"], ["🙄", "eye roll"], ["😬", "grimace"], ["😌", "relieved"],
        ["😴", "sleep tired"], ["🤤", "drool"], ["😷", "mask sick"], ["🤒", "sick"],
        ["🤕", "hurt"], ["🤢", "nauseous"], ["🥵", "hot"], ["🥶", "cold"],
        ["😵", "dizzy"], ["🤯", "mind blown wow"], ["🥳", "party celebrate"], ["😎", "cool sunglasses"],
        ["🤓", "nerd geek"], ["🧐", "monocle"], ["😕", "confused"], ["😟", "worried"],
        ["🙁", "frown sad"], ["😮", "wow surprised"], ["😯", "hushed"], ["😲", "astonished"],
        ["😳", "flushed"], ["🥺", "pleading"], ["😦", "frowning"], ["😢", "cry sad"],
        ["😭", "sob cry"], ["😱", "scream shock"], ["😖", "confounded"], ["😣", "persevere"],
        ["😞", "disappointed"], ["😓", "sweat"], ["😩", "weary"], ["😫", "tired"],
        ["🥱", "yawn"], ["😤", "triumph"], ["😡", "angry mad"], ["😠", "angry"],
        ["🤬", "swear"], ["😈", "devil"], ["💀", "skull dead"], ["💩", "poop"],
        ["🤡", "clown"], ["👻", "ghost"], ["👽", "alien"], ["🤖", "robot"],
        ["😺", "cat smile"], ["🙈", "see no evil"], ["🙉", "hear no evil"], ["🙊", "speak no evil"],
      ],
    },
    {
      id: "gestures",
      label: "Gestures",
      emojis: [
        ["👍", "thumbs up yes good"], ["👎", "thumbs down no"], ["👌", "ok perfect"], ["✌️", "peace victory"],
        ["🤞", "fingers crossed"], ["🤟", "love you"], ["🤘", "rock"], ["🤙", "call me"],
        ["👈", "point left"], ["👉", "point right"], ["👆", "point up"], ["👇", "point down"],
        ["☝️", "index up"], ["✋", "hand stop"], ["🤚", "raised back hand"], ["🖐️", "hand"],
        ["🖖", "vulcan"], ["👋", "wave hello hi bye"], ["🤝", "handshake deal welcome"], ["🙏", "pray thanks please"],
        ["💪", "strong muscle"], ["👏", "clap bravo"], ["🙌", "raise hands celebrate"], ["👐", "open hands"],
        ["🤲", "palms up"], ["✍️", "write"], ["💅", "nail polish"], ["🤳", "selfie"],
        ["💃", "dance woman"], ["🕺", "dance man"], ["👀", "eyes look"], ["🧠", "brain smart"],
      ],
    },
    {
      id: "hearts",
      label: "Hearts",
      emojis: [
        ["❤️", "heart love red"], ["🧡", "orange heart"], ["💛", "yellow heart"], ["💚", "green heart"],
        ["💙", "blue heart"], ["💜", "purple heart"], ["🖤", "black heart"], ["🤍", "white heart"],
        ["🤎", "brown heart"], ["💔", "broken heart"], ["❣️", "heart exclamation"], ["💕", "two hearts love"],
        ["💞", "revolving hearts"], ["💓", "beating heart"], ["💗", "growing heart"], ["💖", "sparkling heart"],
        ["💘", "heart arrow"], ["💝", "heart gift"], ["💟", "heart decoration"], ["😻", "heart eyes cat"],
        ["💋", "kiss lips"], ["💯", "100 perfect"], ["💢", "anger"], ["💥", "boom explosion"],
      ],
    },
    {
      id: "fun",
      label: "Fun",
      emojis: [
        ["🎉", "party tada congrats"], ["🎊", "confetti celebrate"], ["🎈", "balloon party"], ["🎁", "gift present"],
        ["🎂", "cake birthday"], ["🍾", "champagne celebrate"], ["🥂", "cheers toast"], ["🎓", "graduation cap school"],
        ["🏆", "trophy win"], ["🥇", "gold medal first"], ["🥳", "party face"], ["🎯", "target bullseye"],
        ["🔥", "fire hot lit"], ["✨", "sparkles shine"], ["⭐", "star"], ["🌟", "glowing star"],
        ["💫", "dizzy stars"], ["⚡", "lightning fast"], ["🚀", "rocket launch lets go"], ["💡", "idea lightbulb"],
        ["📚", "books study"], ["📝", "notes write"], ["💻", "laptop computer"], ["📱", "phone mobile"],
        ["📸", "camera photo"], ["🎵", "music note"], ["🎬", "clapper video"], ["🎨", "art palette design"],
        ["🛠️", "tools build"], ["📈", "chart growth"], ["💰", "money bag"], ["💸", "money wings"],
      ],
    },
    {
      id: "food",
      label: "Food",
      emojis: [
        ["🍽️", "plate food"], ["🍲", "stew pot"], ["🍛", "curry rice jollof"], ["🍚", "rice"],
        ["🍗", "chicken"], ["🍖", "meat"], ["🐟", "fish"], ["🍤", "shrimp"],
        ["🍌", "banana"], ["🍍", "pineapple"], ["🥭", "mango"], ["🍉", "watermelon"],
        ["🥥", "coconut"], ["🥑", "avocado"], ["🍅", "tomato"], ["🌶️", "pepper spicy"],
        ["☕", "coffee tea"], ["🍵", "tea"], ["🥤", "drink"], ["🧃", "juice"],
        ["🍰", "cake"], ["🍩", "donut"], ["🍪", "cookie"], ["🍫", "chocolate"],
        ["🍿", "popcorn movie"], ["🥘", "paella food"], ["🍜", "noodles"], ["🍕", "pizza"],
        ["🍔", "burger"], ["🍟", "fries"], ["🌮", "taco"], ["🍎", "apple"],
      ],
    },
    {
      id: "symbols",
      label: "Symbols",
      emojis: [
        ["✅", "check done yes"], ["❌", "cross no wrong"], ["❗", "exclamation"], ["❓", "question"],
        ["⚠️", "warning"], ["🔔", "bell notification"], ["🔒", "lock private"], ["🔑", "key"],
        ["💬", "chat message"], ["📢", "announce megaphone"], ["📌", "pin"], ["🔗", "link"],
        ["📎", "paperclip attach"], ["📅", "calendar date"], ["⏰", "alarm time"], ["⌛", "hourglass wait"],
        ["➡️", "right arrow"], ["⬅️", "left arrow"], ["⬆️", "up arrow"], ["⬇️", "down arrow"],
        ["🔄", "refresh"], ["➕", "plus add"], ["➖", "minus"], ["✔️", "check"],
        ["🆗", "ok"], ["🆕", "new"], ["🆒", "cool"], ["🆙", "up"],
        ["♻️", "recycle"], ["🇬🇭", "ghana flag"], ["🌍", "africa world globe"], ["🌞", "sun"],
      ],
    },
  ];

  function renderEmojiTabs() {
    emojiTabs.innerHTML = "";
    EMOJI_GROUPS.forEach((group) => {
      const button = document.createElement("button");
      button.type = "button";
      button.role = "tab";
      const active = group.id === emojiGroup && !emojiSearchTerm;
      button.className = `shrink-0 rounded-lg px-2 py-1 text-[11px] font-semibold transition ${
        active ? "bg-brand text-white" : "bg-gray-50 text-gray-500 hover:bg-gray-100 hover:text-gray-700"
      }`;
      button.textContent = group.label;
      button.dataset.group = group.id;
      button.setAttribute("aria-selected", active ? "true" : "false");
      emojiTabs.appendChild(button);
    });
  }

  function renderEmojis() {
    renderEmojiTabs();
    let list;
    if (emojiSearchTerm) {
      const needle = emojiSearchTerm.toLowerCase();
      list = [];
      EMOJI_GROUPS.forEach((group) => {
        group.emojis.forEach(([char, keywords]) => {
          if (keywords.includes(needle) || char.includes(needle)) list.push([char, keywords]);
        });
      });
    } else {
      const group = EMOJI_GROUPS.find((g) => g.id === emojiGroup) || EMOJI_GROUPS[0];
      list = group.emojis;
    }
    emojiResults.innerHTML = "";
    if (!list.length) {
      const message = document.createElement("p");
      message.className = "col-span-8 py-6 text-center text-xs text-gray-400";
      message.textContent = "No emoji found.";
      emojiResults.appendChild(message);
      return;
    }
    list.forEach(([char, keywords]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "chat-emoji-btn flex h-9 w-9 items-center justify-center";
      button.textContent = char;
      button.title = keywords.split(" ")[0];
      button.setAttribute("aria-label", keywords);
      button.dataset.emoji = char;
      emojiResults.appendChild(button);
    });
  }

  function openEmoji() {
    closeGif();
    emojiPicker.classList.remove("hidden");
    emojiBtn.setAttribute("aria-expanded", "true");
    renderEmojis();
  }

  function closeEmoji() {
    emojiPicker.classList.add("hidden");
    emojiBtn.setAttribute("aria-expanded", "false");
  }

  function insertAtCaret(text) {
    const start = input.selectionStart == null ? input.value.length : input.selectionStart;
    const end = input.selectionEnd == null ? input.value.length : input.selectionEnd;
    input.value = input.value.slice(0, start) + text + input.value.slice(end);
    const caret = start + text.length;
    input.focus();
    input.setSelectionRange(caret, caret);
    autoGrow();
  }

  emojiBtn.addEventListener("click", () => {
    if (emojiPicker.classList.contains("hidden")) openEmoji();
    else closeEmoji();
  });
  emojiClose.addEventListener("click", closeEmoji);

  emojiSearch.addEventListener("input", () => {
    emojiSearchTerm = emojiSearch.value.trim();
    renderEmojis();
  });
  emojiSearch.addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault();
  });

  emojiTabs.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-group]");
    if (!tab) return;
    emojiGroup = tab.dataset.group;
    emojiSearchTerm = "";
    emojiSearch.value = "";
    renderEmojis();
  });

  emojiResults.addEventListener("click", (event) => {
    const button = event.target.closest("[data-emoji]");
    if (!button) return;
    insertAtCaret(button.dataset.emoji);
  });

  // ---------------------------------------------------------------------
  // GIF picker
  // ---------------------------------------------------------------------
  function renderGifResults(results, provider) {
    gifResults.innerHTML = "";
    gifProvider.textContent =
      provider === "giphy" ? "Powered by GIPHY" : "Reaction GIF pack";
    if (!results.length) {
      const message = document.createElement("p");
      message.className = "col-span-full py-6 text-center text-xs text-gray-400";
      message.textContent = "No GIFs found. Try another search.";
      gifResults.appendChild(message);
      return;
    }
    results.forEach((item) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className =
        "gif-item group relative h-full w-full overflow-hidden rounded-xl border border-gray-100 bg-gray-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand";
      button.title = item.title || "GIF";
      button.dataset.url = item.url;
      button.dataset.preview = item.preview || item.url;
      button.dataset.title = item.title || "GIF";
      const image = document.createElement("img");
      image.src = item.preview || item.url;
      image.alt = item.title || "GIF";
      image.loading = "lazy";
      image.className = "h-full w-full object-cover transition duration-200 group-hover:scale-105";
      button.appendChild(image);
      gifResults.appendChild(button);
    });
  }

  async function loadGifs(query) {
    const requestId = ++gifFetchId;
    gifResults.innerHTML = "";
    const loading = document.createElement("p");
    loading.className = "col-span-full py-6 text-center text-xs text-gray-400";
    loading.textContent = "Loading GIFs…";
    gifResults.appendChild(loading);
    try {
      const response = await fetch(`${gifsUrl}?q=${encodeURIComponent(query || "")}`, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      const type = response.headers.get("content-type") || "";
      if (!type.includes("application/json")) throw new Error("Could not load GIFs.");
      const data = await response.json();
      if (requestId !== gifFetchId) return;
      if (!response.ok || !data.ok) throw new Error(data.error || "Could not load GIFs.");
      renderGifResults(data.results || [], data.provider || "local");
    } catch (error) {
      if (requestId !== gifFetchId) return;
      gifResults.innerHTML = "";
      const message = document.createElement("p");
      message.className = "col-span-full py-6 text-center text-xs text-gray-400";
      message.textContent = "Couldn't load GIFs. Try again.";
      gifResults.appendChild(message);
      gifProvider.textContent = "";
    }
  }

  function openGif() {
    closeEmoji();
    gifPicker.classList.remove("hidden");
    gifBtn.setAttribute("aria-expanded", "true");
    if (!gifLoaded) {
      gifLoaded = true;
      loadGifs(gifSearch.value.trim());
    }
  }

  function closeGif() {
    gifPicker.classList.add("hidden");
    gifBtn.setAttribute("aria-expanded", "false");
  }

  gifBtn.addEventListener("click", () => {
    if (gifPicker.classList.contains("hidden")) openGif();
    else closeGif();
  });
  gifClose.addEventListener("click", closeGif);

  gifSearch.addEventListener("input", () => {
    window.clearTimeout(gifSearchTimer);
    gifSearchTimer = window.setTimeout(() => loadGifs(gifSearch.value.trim()), 350);
  });
  gifSearch.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      window.clearTimeout(gifSearchTimer);
      loadGifs(gifSearch.value.trim());
    }
  });

  gifResults.addEventListener("click", (event) => {
    const button = event.target.closest(".gif-item");
    if (!button) return;
    showGifPreview(button.dataset.url, button.dataset.preview, button.dataset.title);
    closeGif();
    clearError();
    input.focus();
  });

  // ---------------------------------------------------------------------
  // Attachments (upload, GIF preview, drag & drop, paste)
  // ---------------------------------------------------------------------
  function revokePreview() {
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = null;
    }
  }

  function resetMediaSelection() {
    revokePreview();
    gifUrlInput.value = "";
    attachmentThumb.innerHTML = "";
    hideFlex(attachmentPreview);
  }

  function clearSelectedMedia() {
    resetMediaSelection();
    fileInput.value = "";
  }

  function showFilePreview(file) {
    // Keep the chosen file in the input; only reset the GIF/preview state.
    resetMediaSelection();
    const ext = (file.name.split(".").pop() || "").toUpperCase();
    if (file.type.startsWith("image/") || file.type.startsWith("video/")) {
      previewObjectUrl = URL.createObjectURL(file);
      const element = document.createElement(file.type.startsWith("image/") ? "img" : "video");
      element.src = previewObjectUrl;
      element.className = "h-full w-full object-cover";
      if (element.tagName === "VIDEO") {
        element.muted = true;
        element.playsInline = true;
      }
      attachmentThumb.appendChild(element);
    } else {
      const badge = document.createElement("span");
      badge.textContent = ext.slice(0, 4) || "FILE";
      attachmentThumb.appendChild(badge);
    }
    attachmentName.textContent = file.name;
    attachmentSize.textContent = formatBytes(file.size);
    showFlex(attachmentPreview);
  }

  function showGifPreview(url, preview, title) {
    resetMediaSelection();
    // A GIF replaces any file that was picked earlier.
    fileInput.value = "";
    gifUrlInput.value = url;
    const image = document.createElement("img");
    image.src = preview || url;
    image.alt = "";
    image.className = "h-full w-full object-cover";
    attachmentThumb.appendChild(image);
    attachmentName.textContent = `GIF · ${title || "Reaction"}`;
    attachmentSize.textContent = "GIF";
    showFlex(attachmentPreview);
  }

  function validateFile(file) {
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      return "That file type isn't supported. Send a photo, video, audio clip, PDF or document.";
    }
    const limit = VIDEO_EXTENSIONS.has(ext) ? MAX_VIDEO_BYTES : MAX_FILE_BYTES;
    if (file.size > limit) {
      return `Files can be up to ${Math.round(limit / (1024 * 1024))} MB.`;
    }
    return "";
  }

  function acceptFile(file) {
    if (!file) return;
    const error = validateFile(file);
    if (error) {
      clearSelectedMedia();
      showError(error);
      return;
    }
    clearError();
    closeGif();
    closeEmoji();
    showFilePreview(file);
    input.focus();
  }

  attachBtn.addEventListener("click", () => fileInput.click());

  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    if (file) acceptFile(file);
  });

  attachmentClear.addEventListener("click", () => {
    clearSelectedMedia();
    input.focus();
  });

  function assignDroppedFiles(files) {
    if (!files || !files.length) return;
    try {
      const transfer = new DataTransfer();
      transfer.items.add(files[0]);
      fileInput.files = transfer.files;
    } catch (error) {
      showError("Couldn't attach that file. Try the attachment button instead.");
      return;
    }
    fileInput.dispatchEvent(new Event("change", { bubbles: true }));
  }

  ["dragenter", "dragover"].forEach((eventName) => {
    chatSection.addEventListener(eventName, (event) => {
      if (!event.dataTransfer || !Array.from(event.dataTransfer.types || []).includes("Files")) return;
      event.preventDefault();
      chatSection.classList.add("chat-drop-active");
    });
  });

  chatSection.addEventListener("dragleave", (event) => {
    if (event.relatedTarget && chatSection.contains(event.relatedTarget)) return;
    chatSection.classList.remove("chat-drop-active");
  });

  chatSection.addEventListener("drop", (event) => {
    event.preventDefault();
    chatSection.classList.remove("chat-drop-active");
    if (event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files.length) {
      assignDroppedFiles(event.dataTransfer.files);
    }
  });

  input.addEventListener("paste", (event) => {
    const files = event.clipboardData && event.clipboardData.files;
    if (files && files.length) {
      event.preventDefault();
      assignDroppedFiles(files);
    }
  });

  // ---------------------------------------------------------------------
  // Reply state
  // ---------------------------------------------------------------------
  function setReply(id, author, snippet) {
    replyInput.value = id;
    replyAuthor.textContent = author;
    replySnippet.textContent = snippet || "";
    showFlex(replyPreview);
    input.focus();
  }

  function clearReply() {
    replyInput.value = "";
    hideFlex(replyPreview);
  }

  replyCancel.addEventListener("click", () => {
    clearReply();
    input.focus();
  });

  // ---------------------------------------------------------------------
  // Message actions: reply, like, pin, delete
  // ---------------------------------------------------------------------
  messagesEl.addEventListener("click", (event) => {
    const replyBtn = event.target.closest(".js-reply-btn");
    if (replyBtn) {
      setReply(replyBtn.dataset.id, replyBtn.dataset.author, replyBtn.dataset.snippet);
      closeEmoji();
      closeGif();
      return;
    }
    const deleteBtn = event.target.closest(".js-delete-btn");
    if (deleteBtn) {
      pendingDelete = {
        url: deleteBtn.dataset.url,
        target: deleteBtn.closest("[data-message-id]"),
      };
      showFlex(deleteModal);
      deleteConfirm.disabled = false;
      deleteConfirmLabel.textContent = "Delete";
      deleteConfirmSpinner.classList.add("hidden");
      deleteCancel.focus();
    }
  });

  function closeDeleteModal() {
    pendingDelete = null;
    hideFlex(deleteModal);
  }

  deleteCancel.addEventListener("click", closeDeleteModal);
  deleteModal.addEventListener("click", (event) => {
    if (event.target === deleteModal) closeDeleteModal();
  });

  deleteConfirm.addEventListener("click", async () => {
    if (!pendingDelete) return;
    const target = pendingDelete.target;
    deleteConfirm.disabled = true;
    deleteConfirmLabel.textContent = "Deleting…";
    deleteConfirmSpinner.classList.remove("hidden");
    try {
      const response = await fetch(pendingDelete.url, {
        method: "POST",
        headers: { "X-Requested-With": "XMLHttpRequest", "X-CSRFToken": csrfToken() },
        credentials: "same-origin",
      });
      const type = response.headers.get("content-type") || "";
      if (!type.includes("application/json")) throw new Error("Your session may have expired. Refresh and try again.");
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Could not delete the message.");
      if (target) target.remove();
      cleanupDays();
      if (!$$("[data-message-id]", messagesEl).length) emptyEl.classList.remove("hidden");
      closeDeleteModal();
    } catch (error) {
      closeDeleteModal();
      showError(error instanceof TypeError ? "Couldn't reach the server. Check your connection and try again." : error.message);
    }
  });

  function updateLikeButton(button, liked, count) {
    button.dataset.liked = liked ? "1" : "0";
    button.setAttribute("aria-pressed", liked ? "true" : "false");
    const counter = $(".js-like-count", button);
    if (counter && typeof count === "number") counter.textContent = String(count);
    const onClasses = ["border-red-200", "bg-red-50", "text-red-600", "hover:border-red-200"];
    const offClasses = ["border-gray-200", "bg-white", "text-gray-500", "hover:border-red-200", "hover:text-red-600"];
    if (liked) {
      button.classList.remove(...offClasses);
      button.classList.add(...onClasses);
    } else {
      button.classList.remove(...onClasses);
      button.classList.add(...offClasses);
    }
    const filled = $(".js-heart-filled", button);
    const outline = $(".js-heart-outline", button);
    if (filled) filled.classList.toggle("hidden", !liked);
    if (outline) outline.classList.toggle("hidden", liked);
  }

  function updatePinButton(button, pinned) {
    button.dataset.pinned = pinned ? "1" : "0";
    button.setAttribute("aria-pressed", pinned ? "true" : "false");
    button.title = pinned ? "Unpin message" : "Pin message";
    button.setAttribute("aria-label", button.title);
    const onClasses = ["border-gold", "bg-gold", "text-gray-900"];
    const offClasses = ["border-gray-200", "bg-white", "text-gray-400", "hover:border-gold", "hover:text-gray-700"];
    if (pinned) {
      button.classList.remove(...offClasses);
      button.classList.add(...onClasses);
    } else {
      button.classList.remove(...onClasses);
      button.classList.add(...offClasses);
    }
    const article = button.closest("[data-message-id]");
    if (!article) return;
    const existing = $(".js-pin-badge", article);
    if (pinned && !existing) {
      const meta = $(".js-msg-meta", article);
      if (meta) {
        const badge = document.createElement("span");
        badge.className =
          "js-pin-badge inline-flex items-center gap-0.5 rounded-full bg-gold/25 px-1.5 py-0.5 text-[10px] font-bold text-gray-700";
        badge.textContent = "Pinned";
        const time = $("time", meta);
        meta.insertBefore(badge, time || null);
      }
    } else if (!pinned && existing) {
      existing.remove();
    }
  }

  app.addEventListener("submit", async (event) => {
    const likeForm = event.target.closest(".js-like-form");
    const pinForm = event.target.closest(".js-pin-form");
    if (!likeForm && !pinForm) return;
    event.preventDefault();
    const formElement = likeForm || pinForm;
    const button = $("button", formElement);
    if (!button || button.dataset.busy === "1") return;
    button.dataset.busy = "1";
    try {
      const response = await fetch(formElement.action, {
        method: "POST",
        body: new FormData(formElement),
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      const type = response.headers.get("content-type") || "";
      if (!type.includes("application/json")) throw new Error("Your session may have expired. Refresh and try again.");
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Something went wrong.");
      if (likeForm) updateLikeButton(button, Boolean(data.liked), data.count);
      else updatePinButton(button, Boolean(data.pinned));
    } catch (error) {
      showError(error instanceof TypeError ? "Couldn't reach the server. Check your connection and try again." : error.message);
    } finally {
      delete button.dataset.busy;
    }
  });

  // ---------------------------------------------------------------------
  // Composer: send, auto-grow, Enter to send
  // ---------------------------------------------------------------------
  function setSending(sending) {
    sendBtn.disabled = sending;
    input.readOnly = sending;
    sendIcon.classList.toggle("hidden", sending);
    sendSpinner.classList.toggle("hidden", !sending);
    sendBtn.setAttribute("aria-busy", sending ? "true" : "false");
  }

  function resetComposer() {
    clearSelectedMedia();
    clearReply();
    form.reset();
    autoGrow();
    gifLoaded = false;
    closeGif();
    closeEmoji();
  }

  input.addEventListener("input", autoGrow);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (typeof form.requestSubmit === "function") form.requestSubmit();
      else form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sendBtn.disabled) return;
    clearError();
    const body = input.value.trim();
    const hasFile = fileInput.files && fileInput.files.length > 0;
    const gifUrl = gifUrlInput.value.trim();
    if (!body && !hasFile && !gifUrl) {
      showError("Write a message or attach something first.");
      input.focus();
      return;
    }
    setSending(true);
    try {
      const response = await fetch(sendUrl, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      const type = response.headers.get("content-type") || "";
      if (!type.includes("application/json")) throw new Error("Your session may have expired. Refresh the page and try again.");
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Could not send your message.");
      appendMessage(data.message);
      lastId = Math.max(lastId, Number(data.last_id) || Number(data.message.id) || lastId);
      resetComposer();
      stickToBottom = true;
      window.requestAnimationFrame(() => scrollToBottom(true));
    } catch (error) {
      showError(error instanceof TypeError ? "Couldn't reach the server. Check your connection and try again." : error.message);
    } finally {
      setSending(false);
      input.focus();
    }
  });

  // ---------------------------------------------------------------------
  // Global dismissal handlers
  // ---------------------------------------------------------------------
  document.addEventListener("click", (event) => {
    if (!emojiPicker.classList.contains("hidden") && !emojiPicker.contains(event.target) && !emojiBtn.contains(event.target)) {
      closeEmoji();
    }
    if (!gifPicker.classList.contains("hidden") && !gifPicker.contains(event.target) && !gifBtn.contains(event.target)) {
      closeGif();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!deleteModal.classList.contains("hidden")) closeDeleteModal();
    else if (!emojiPicker.classList.contains("hidden")) closeEmoji();
    else if (!gifPicker.classList.contains("hidden")) closeGif();
  });

  autoGrow();
})();
