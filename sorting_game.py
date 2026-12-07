SORTING_GAME_HTML = """
<style>
#eco-games.sorting { width:min(780px, calc(100vw - 16px)); }
#eco-games.sorting :is(#eco-game-progress,#eco-game-prompt,#eco-game-feedback):empty { display:none; }
#eco-sort { margin:12px 0; }
#sort-tray {
  position:relative; isolation:isolate; height:clamp(295px,57dvh,460px); overflow:hidden;
  border:5px solid #536e64; border-radius:17px; background:#243e38;
  box-shadow:inset 0 0 0 2px #172f29,inset 0 0 0 9px #34534a;
}
#sort-tray::before {
  content:""; position:absolute; inset:15px 11px 28%; border:1px solid #59796e; border-radius:12px;
  background:repeating-linear-gradient(0deg,#2c4941 0 35px,#35544b 35px 36px);
  box-shadow:0 0 0 3px #203731,inset 0 0 24px #172f29; pointer-events:none;
}
#sort-count { position:absolute; top:10px; right:18px; margin:0; color:#f0f7e9; font-weight:700; }
#sort-rack { position:absolute; inset:auto 7px 7px; display:flex; gap:4px; background:#172e28; border-radius:8px; padding:4px; }
#eco-games #eco-sort .sort-bin {
  flex:1; min-width:0; height:clamp(58px,15vw,108px); position:relative; isolation:isolate;
  border:0; background:transparent; padding:0; color:#fff; font-size:clamp(10px,3vw,18px);
}

.sort-bin canvas { display:block; width:100%; height:100%; object-fit:fill; pointer-events:none; }
#sort-difficulty:not([hidden]) { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
#sort-difficulty h3 { margin:0; flex-basis:100%; }
#eco-games #eco-sort.easy .sort-bin-label {
  display:block; color:#f8f3d9; font-size:clamp(8px,2.1vw,12px); line-height:1.15;
  overflow-wrap:anywhere; text-align:center;
}
#eco-games #eco-sort .sort-bin-label { display:none; }
#eco-sort.easy #sort-rack { align-items:start; }
#eco-sort.easy .sort-bin { margin-bottom:2em; }
#eco-games #eco-sort .sort-bin.hint {
  outline:3px solid #fbda72; outline-offset:-2px; border-radius:7px; background:#635524;
}
#eco-sort .sort-bin.hint canvas { filter:drop-shadow(0 0 6px #ffda7e); }

#eco-games #eco-sort .sort-bin.miss {
  outline:3px solid #ff6959; outline-offset:-2px; border-radius:7px; background:#872b32;
}
.sort-bin.miss::after {
  content:"×"; position:absolute; top:-5px; right:0; width:22px; height:22px; text-align:center;
  border-radius:50%; background:#ff6959; color:#261315; font:900 20px/22px sans-serif;
}
@media (prefers-reduced-motion:no-preference) {
  .sort-bin.miss canvas { animation:sort-reject .3s ease-out; }
  @keyframes sort-reject {
    25%,75% { transform:translateX(-4px); }
    50% { transform:translateX(4px); }
  }
}
#eco-games #eco-sort .sort-piece {
  position:absolute; z-index:2; width:min(clamp(38px,13%,70px),var(--piece-limit,70px)); aspect-ratio:1; min-height:0;
  border:0; background:transparent; padding:0; touch-action:none; cursor:grab;
  transform:translate(-50%,-50%) rotate(var(--angle)); user-select:none;
}
.sort-piece canvas { width:100%; display:block; pointer-events:none; }
#eco-games #eco-sort .sort-piece[aria-pressed="true"] { z-index:3; filter:drop-shadow(0 0 4px #fff3a7); }
.sort-bin.hit { filter:drop-shadow(0 0 5px #adfe9a); }
#sort-replay { margin-top:8px; }
</style>
<section id="eco-sort" aria-label="Рассортируй отходы" hidden>
  <div id="sort-difficulty">
    <h3>Выбери сложность</h3>
    <button id="sort-easy" type="button">
      <i class="entry-icon fa fa-lightbulb-o" aria-hidden="true"></i>
      <span class="entry-copy">Лёгкий<small>8 предметов. После двух ошибок с одним предметом подсветится нужный контейнер.</small></span>
      <i class="entry-arrow fa fa-angle-right" aria-hidden="true"></i>
    </button>
    <button id="sort-hard" type="button">
      <i class="entry-icon fa fa-bolt" aria-hidden="true"></i>
      <span class="entry-copy">Сложный<small>12 предметов. Ориентируйся только на рисунки контейнеров.</small></span>
      <i class="entry-arrow fa fa-angle-right" aria-hidden="true"></i>
    </button>
  </div>
  <div id="sort-tray" hidden>
    <p id="sort-count" role="status"></p>
    <div id="sort-rack" role="group" aria-label="Контейнеры"></div>
  </div>
  <button id="sort-replay" type="button" hidden>Сыграть ещё раз</button>
</section>
<script>
(() => {
  const game = document.getElementById("eco-sort");
  const difficulty = document.getElementById("sort-difficulty");
  const easyButton = document.getElementById("sort-easy");
  const tray = document.getElementById("sort-tray");
  const rack = document.getElementById("sort-rack");
  const count = document.getElementById("sort-count");
  const replay = document.getElementById("sort-replay");
  const bins = [
    ["#566c99","Бумага"], ["#786018","ПЭТ-пластик"], ["#356d52","Стекло"],
    ["#914632","Батарейки"], ["#665483","Электроника"], ["#57645a","Общие отходы"],
  ];
  // Painted shapes in a 64 by 64 frame, from the silhouette to the highlights.
  const art = [
    ["Коробка",0,"#b78248","M6 22 32 10 57 21 54 49 30 58 8 46Z",
      ["#e6b775","M6 22 32 10 57 21 31 34Z"],["#8b5533","M31 34 57 21 54 49 30 58Z"],["#f2ce89","M17 16 24 13 48 26 47 37 40 40 40 30Z"],
      ["#fff1cc","M12 31 25 37V46L12 40Z"],["#534031","M14 34 23 38V40L14 36Z M14 37 20 40V42L14 39Z"]],
    ["Лист бумаги",0,"#f5ebc7","M13 8 42 5 54 17 51 56 10 59Z",
      ["#c6c296","M42 5 42 18 54 17Z"],["#859c8b","M19 26 45 24 45 27 19 29Z M18 34 43 32 43 35 18 37Z M17 42 37 40 37 43 17 45Z"],
      ["#ed8870","M15 12H17L14 54H12Z"],["#50677c","M20 16 36 14V19L20 21Z"]],
    ["ПЭТ-бутылка",1,"#80cad2","M24 7H40V16L47 26 45 35 48 48Q49 59 32 58 15 59 16 48L19 35 17 26 24 16Z",
      ["#e3bf52","M23 5H41V13H23Z"],["#338899","M17 28Q33 34 47 28L46 42Q31 47 18 41Z"],["#d9f6ec","M25 19 28 20 24 30 25 49 22 50 21 31Z M30 35 40 34 40 38 30 39Z"],
      ["#337389","M18 24H46V26H18Z M17 47H47V50H17Z M23 54H41V56H23Z"],["#fff8e5","M32 30Q21 42 32 42Q43 42 32 30Z"]],
    ["Банка",2,"#7cad88","M18 10H46V20Q53 23 53 31V51Q52 58 32 58T11 51V31Q11 23 18 20Z",
      ["#bd6855","M16 8H48V18H16Z"],["#cee9b1","M18 29 22 27V49L18 48Z"],["#428363","M13 43Q29 52 51 43V50Q50 56 32 56T13 50Z"],
      ["#f3ffdd","M24 24H29V39H24Z M37 26H44V29H37Z M21 48Q32 53 44 48V51Q32 56 21 51Z"],["#793c31","M18 15H46V18H18Z"]],
    ["Батарейка AA",3,"#e1a34b","M26 5H38V11H45V54Q43 60 32 60T19 54V11H26Z",
      ["#546b66","M20 31H44V54Q32 61 20 54Z"],["#fff1c8","M30 17H34V22H39V26H34V31H30V26H25V22H30Z"],
      ["#fff8da","M27 43H37V46H27Z"],["#bfc9bd","M27 6H37V10H27Z M23 53H41V56H23Z"]],
    ["Батарейка AAA",3,"#d7816e","M27 5H37V10H42V55Q32 61 22 55V10H27Z",
      ["#534d71","M23 28H41V54Q32 59 23 54Z"],["#ffeac7","M30 14H34V18H38V22H34V26H30V22H26V18H30Z"],
      ["#fff8da","M27 43H37V46H27Z"],["#bfc9bd","M27 6H37V10H27Z M23 53H41V56H23Z"]],
    ["Телефон",4,"#596678","M19 5H45Q50 5 50 12V53Q50 59 44 59H20Q14 59 14 53V12Q14 5 19 5Z",
      ["#273b50","M18 13H46V49H18Z"],["#7b9da7","M19 15H34L19 40Z"],["#ccd9cf","M28 52H36V55H28Z M31 17 33 28 44 33 38 36 42 46 35 39 30 42 32 34 22 32 32 30Z"],
      ["#17252c","M26 8H38V11H26Z"],["#f5bf6a","M21 17H27V23H21Z"],["#74d4b3","M30 17H36V23H30Z"]],
    ["Мышь",4,"#c8a9b5","M32 14Q49 12 49 32V43Q49 59 32 59T15 43V32Q15 12 32 14Z",
      ["#765d77","M31 14H34V34H31Z M16 32H48V35H16Z"],["#263b46","M31 15V8Q31 3 39 3H47V6H39Q34 6 34 10V15Z"],
      ["#343345","M28 19Q32 15 36 19V28Q32 32 28 28Z"],["#f2d4be","M30 20H34V26H30Z M20 36H23V47H20Z"]],
    ["Испачканная бумажная салфетка",5,"#fff9e9","M7 10H48L57 19V54H13L7 48Z",
      ["#cdcabe","M7 10 15 18V50H57V54H13L7 48Z M48 10V19H57Z"],
      ["#e5dfd1","M16 19H54V22H16Z M19 23H21V47H19Z M25 23H27V47H25Z M16 44H50V46H16Z"],
      ["#cc7838","M28 25C31 19 41 22 40 28C53 28 51 39 44 39C42 46 33 44 32 39C23 40 22 30 28 25Z"],
      ["#a04c28","M32 28Q40 24 41 33T32 36Z M19 25a3 3 0 1 0 6 0a3 3 0 1 0 -6 0 M45 45a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"]],
    ["Газета",0,"#ddd9be","M10 15 47 8 55 18 55 52 15 57 8 48Z",
      ["#a6ab98","M47 8 55 18 48 20Z M15 25 43 20 43 23 15 28Z M16 32 43 27 43 30 16 35Z M17 42 46 36 46 39 17 45Z"],["#797b66","M20 17 39 14 39 18 20 21Z"],
      ["#394d54","M15 17 44 12V18L15 23Z M16 29 30 26V39L16 42Z M34 29 48 26V29L34 32Z M34 35 48 32V35L34 38Z M17 47 47 42V45L17 50Z"]],
    ["Бутылка из-под газировки",1,"#a9cb79","M26 5H38V18L49 30 44 43 47 54Q31 61 17 54L19 43 15 30 26 18Z",
      ["#b65842","M24 5H40V13H24Z M16 31Q32 37 48 31L45 42Q30 47 19 42Z"],["#fff0c7","M22 35 40 36 38 40 23 39Z"],
      ["#487c57","M18 26H46V29H18Z M19 46H45V49H19Z M21 51H43V53H21Z"],["#ebffc6","M21 19 25 17 21 26 18 26Z"]],
    ["Стеклянная бутылка",2,"#588b62","M26 5H38V22Q38 27 47 32L49 55Q33 61 15 55L17 32Q26 26 26 22Z",
      ["#abd295","M28 10H31V24Q29 28 23 33L22 50 19 50 20 31 28 24Z"],["#ebd39e","M17 35Q33 38 47 35L48 47Q32 52 16 47Z"],
      ["#ceeeae","M26 8H38V11H26Z M21 37H25V46H21Z"],["#274c36","M18 52Q32 55 46 52V56H18Z"]],
    ["Батарейка-таблетка",3,"#aeb9bd","M7 25Q8 14 31 13T57 25V38Q56 50 32 51T7 38Z",
      ["#637e87","M7 28Q33 45 57 27V38Q56 50 32 51T7 38Z"],["#e9ead9","M11 25Q12 17 32 17T53 25Q45 33 32 33T11 25Z"],["#5d6e72","M30 19H34V23H40V26H34V30H30V26H24V23H30Z"],
      ["#fafffb","M12 33Q17 37 22 37V43Q14 41 12 39Z"]],
    ["Калькулятор",4,"#c0ab85","M14 5H49L53 56 9 58Z",
      ["#364c43","M17 12H46V26H17Z"],["#a5bf90","M21 15H43V23H21Z"],["#665547","M17 31H24V37H17Z M28 31H35V37H28Z M39 31H46V37H39Z M17 42H24V48H17Z M28 42H35V48H28Z M39 42H46V48H39Z"],
      ["#e67e46","M39 42H46V48H39Z"],["#243c35","M35 16H41V22H35Z M28 16H33V22H28Z"],["#c6e2ba","M37 17H39V21H37Z M30 17H31V21H30Z"]],
    ["Испачканный стаканчик из-под кофе",5,"#fff3d9","M10 13Q32 2 54 13L52 21 44 56Q32 61 20 56L12 21Z",
      ["#d7bfa2","M12 17Q32 26 52 17L51 23Q31 30 13 23Z M37 27L51 21 44 56 35 58Z"],
      ["#673727","M13 14Q32 5 51 14Q30 22 13 14Z M41 15Q47 13 45 24T41 23Z"],
      ["#b85536","M14 27Q32 32 50 27L46 46Q32 51 18 46Z"],
      ["#fff0cf","M28 34C18 47 38 49 39 37Q39 29 28 34Z"],
      ["#8c4529","M36 32Q29 37 30 46L33 45Q31 40 38 34Z"]],
  ];
  let selected = null;
  let drag = null;
  let roundSize = 0;
  let easy = false;
  const misses = new WeakMap();
  const flashTimers = new WeakMap();

  function sprite(fill, outline, layers) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext("2d");
    ctx.scale(2, 2);
    ctx.lineJoin = "round";
    ctx.lineWidth = 2.8;
    ctx.strokeStyle = "#192e28";
    const shape = new Path2D(outline);
    ctx.shadowColor = "#10251fa0";
    ctx.shadowOffsetY = 3;
    ctx.shadowBlur = 3;
    ctx.fillStyle = fill;
    ctx.fill(shape);
    ctx.shadowColor = "transparent";
    for (const [color, path] of layers) {
      ctx.fillStyle = color;
      ctx.fill(new Path2D(path));
    }
    ctx.stroke(shape);
    return canvas;
  }

  function binSprite(color, index) {
    const canvas = sprite(color, "M4 19 11 8 54 8 60 19 55 26 51 58 16 58 10 26Z", [
      ["#11282066","M45 25H55L51 58H16L15 52H41Z"],
      ["#ffffff44","M13 24H19L23 52H18Z M11 11H52L56 16H8Z"],
      ["#112820","M11 18H53L50 22H14Z"],
      ["#23342d","M19 29H46V49H19Z"],
      ["#aec1b4","M22 53H25V56H22Z M42 53H45V56H42Z"],
    ]);
    const ctx = canvas.getContext("2d");
    // Signs depict the materials so they are readable at small sizes.
    const signs = [
      "M23 29H35L41 35V49H23Z M35 29V35H41 M27 39H36 M27 44H34",
      "M29 29H35 M29 32H35L39 36V47Q39 49 36 49H28Q25 49 25 47V36Z M26 38H38 M26 42H38 M26 46H38",
      "M23 30H41 M24 34H40Q43 36 43 39V46Q43 49 40 49H24Q21 49 21 46V39Q21 36 24 34Z M26 39V44 M30 38H32",
      "M25 32H39V49H25Z M30 29H34 M29 38H35 M32 35V41 M29 45H35",
      "M21 30H43V44H21Z M32 44V49 M26 49H38 M25 37L29 34",
      "M29 34L26 29 32 30 38 29 35 34Z M28 34H36Q46 47 39 49H25Q18 47 28 34Z M29 39L27 44",
    ];
    const sticker = new Path2D("M19 25H45L49 29V49L45 53H19L15 49V29Z");
    ctx.fillStyle = "#263b34";
    ctx.fill(sticker);
    ctx.strokeStyle = "#c4d2bc";
    ctx.lineWidth = 0.9;
    ctx.stroke(sticker);
    ctx.strokeStyle = "#fff3d8";
    ctx.lineWidth = 2.15;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke(new Path2D(signs[index]));
    return canvas;
  }

  function shuffled(items) {
    const result = [...items];
    for (let i = result.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [result[i], result[j]] = [result[j], result[i]];
    }
    return result;
  }

  function updateHint() {
    const target = easy && selected && misses.get(selected) >= 2 ? selected.dataset.bin : null;
    for (const bin of rack.children) bin.classList.toggle("hint", bin.dataset.bin === target);
  }

  function select(piece) {
    selected?.setAttribute("aria-pressed", "false");
    selected = piece;
    selected?.setAttribute("aria-pressed", "true");
    updateHint();
  }

  function position(piece, x, y) {
    const padX = piece.offsetWidth / (2 * tray.clientWidth) * 100;
    const padY = piece.offsetHeight / (2 * tray.clientHeight) * 100;
    piece.style.left = Math.max(padX, Math.min(100 - padX, x)) + "%";
    piece.style.top = Math.max(padY, Math.min(100 - padY, y)) + "%";
  }

  function place(bin) {
    if (!selected) return;
    const correct = bin.dataset.bin === selected.dataset.bin;
    const status = correct ? "hit" : "miss";
    clearTimeout(flashTimers.get(bin));
    bin.classList.remove("hit", "miss");
    bin.classList.add(status);
    flashTimers.set(bin, setTimeout(() => bin.classList.remove(status), correct ? 400 : 800));
    if (!correct) {
      if (easy) {
        misses.set(selected, (misses.get(selected) || 0) + 1);
        updateHint();
      }
      return;
    }
    selected.remove();
    select(null);
    const left = tray.querySelectorAll(".sort-piece").length;
    count.textContent = (roundSize - left) + " / " + roundSize;
    replay.hidden = left > 0;
    (tray.querySelector(".sort-piece") || replay).focus({preventScroll:true});
  }

  tray.addEventListener("pointerdown", event => {
    const piece = event.target.closest(".sort-piece");
    if (!piece || !event.isPrimary || event.button !== 0) return;
    select(piece);
    const rect = piece.getBoundingClientRect();
    drag = {piece, id:event.pointerId, x:event.clientX, y:event.clientY,
      dx:event.clientX - rect.left - rect.width / 2,
      dy:event.clientY - rect.top - rect.height / 2, moved:false};
    piece.setPointerCapture(event.pointerId);
  });
  tray.addEventListener("pointermove", event => {
    if (drag?.id !== event.pointerId) return;
    if (!drag.moved && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 4) return;
    drag.moved = true;
    const rect = tray.getBoundingClientRect();
    position(drag.piece, (event.clientX - rect.left - tray.clientLeft - drag.dx) / tray.clientWidth * 100,
      (event.clientY - rect.top - tray.clientTop - drag.dy) / tray.clientHeight * 100);
  });
  tray.addEventListener("pointerup", event => {
    if (drag?.id !== event.pointerId) return;
    if (drag.moved) {
      const bin = [...rack.children].find(button => {
        const rect = button.getBoundingClientRect();
        return event.clientX >= rect.left && event.clientX <= rect.right &&
          event.clientY >= rect.top && event.clientY <= rect.bottom;
      });
      if (bin) place(bin);
    }
    drag = null;
  });
  tray.addEventListener("lostpointercapture", event => {
    if (drag?.id === event.pointerId) drag = null;
  });

  function chooseDifficulty() {
    game.hidden = false;
    game.closest("dialog").classList.add("sorting");
    difficulty.hidden = false;
    tray.hidden = true;
    replay.hidden = true;
    easyButton.focus();
  }

  function start() {
    game.classList.toggle("easy", easy);
    difficulty.hidden = true;
    tray.hidden = false;
    select(null);
    drag = null;
    replay.hidden = true;
    const pool = shuffled(art);
    const required = bins.map((_, bin) => pool.find(item => item[1] === bin));
    const targetSize = easy ? 8 : 12;
    const extras = pool.filter(item => !required.includes(item));
    const pieces = shuffled([...required, ...extras.slice(0, targetSize - required.length)]);
    roundSize = pieces.length;
    count.textContent = "0 / " + roundSize;
    for (const bin of shuffled(rack.children)) {
      clearTimeout(flashTimers.get(bin));
      bin.classList.remove("hit", "miss");
      bin.querySelector(".sort-bin-label").hidden = !easy;
      rack.append(bin);
    }
    tray.querySelectorAll(".sort-piece").forEach(piece => piece.remove());
    const positions = [
      [12,16], [37,13], [58,18], [82,15],
      [18,37], [41,34], [64,39], [87,35],
      [11,56], [34,54], [57,57], [81,54],
    ];
    const fieldHeight = rack.offsetTop - 8;
    tray.style.setProperty("--piece-limit", Math.floor(fieldHeight / 3.6) + "px");
    for (const [name, bin, fill, outline, ...layers] of pieces) {
      const index = Math.floor(Math.random() * positions.length);
      const [[x,y]] = positions.splice(index, 1);
      const piece = document.createElement("button");
      piece.type = "button";
      piece.className = "sort-piece";
      piece.dataset.bin = String(bin);
      piece.setAttribute("aria-label", name);
      piece.setAttribute("aria-pressed", "false");
      piece.style.setProperty("--angle", (Math.random() * 48 - 24) + "deg");
      piece.append(sprite(fill, outline, layers));
      piece.addEventListener("click", () => select(piece));
      tray.append(piece);
      const top = (y + Math.random() * 3 - 1.5) / 70 * fieldHeight;
      position(piece, x + Math.random() * 6 - 3, top / tray.clientHeight * 100);
    }
    tray.querySelector(".sort-piece").focus({preventScroll:true});
  }

  bins.forEach(([color, name], index) => {
    const bin = document.createElement("button");
    bin.type = "button";
    bin.className = "sort-bin";
    bin.dataset.bin = String(index);
    bin.setAttribute("aria-label", name);
    const label = document.createElement("span");
    label.className = "sort-bin-label";
    label.textContent = name;
    label.setAttribute("aria-hidden", "true");
    bin.append(binSprite(color, index), label);
    bin.addEventListener("click", () => place(bin));
    rack.append(bin);
  });
  game.addEventListener("sort-start", chooseDifficulty);
  easyButton.addEventListener("click", () => { easy = true; start(); });
  document.getElementById("sort-hard").addEventListener("click", () => { easy = false; start(); });
  replay.addEventListener("click", start);
})();
</script>
""".strip()
