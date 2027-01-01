// Pictures with a request and pointing at a page: the parts that need no window.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  kindOf, boxAt, dragBox, cropRect, pickedLabel, pickName, pointedOf, pointAddress, picNote, cantSee, fitSize,
} from "../src/pictures.js";

const BOXES = [
  { tag: "main", box: [0, 0, 800, 600] },
  { tag: "a", role: "button", text: "Book a table", id: "bk", box: [100, 200, 120, 40], selector: "#bk" },
  { tag: "h1", text: "Sourdough", box: [100, 100, 400, 50] },
];

test("the smallest box under the pointer wins", () => {
  assert.equal(boxAt(BOXES, 150, 220).id, "bk");
  assert.equal(boxAt(BOXES, 700, 500).tag, "main");
  assert.equal(boxAt(BOXES, 900, 900), null);
});

test("parts get plain names", () => {
  assert.equal(kindOf(BOXES[1]), "button");
  assert.equal(kindOf(BOXES[2]), "heading");
  assert.equal(kindOf({ tag: "blink" }), "part");
  assert.equal(kindOf({ area: true }), "area");
  assert.equal(pickedLabel(BOXES[1]), "button “Book a table”");
  assert.equal(pickName(BOXES[1], "index.html"), "“Book a table” button");
  assert.equal(pickName({ area: true }, "index.html"), "Area on index.html");
  assert.equal(pickName({ tag: "img" }), "The picture you pointed at");
});

test("a short drag is a click, a longer one an area inside the page", () => {
  assert.equal(dragBox([10, 10], [14, 30]), null);
  assert.deepEqual(dragBox([50, 60], [10, 20]).box, [10, 20, 40, 40]);
});

test("the crop keeps room around the part and stays inside the picture", () => {
  assert.deepEqual(cropRect([100, 200, 120, 40], 800, 600), { sx: 72, sy: 172, sw: 176, sh: 96 });
  const edge = cropRect([780, 590, 50, 50], 800, 600);
  assert.ok(edge.sx + edge.sw <= 800 && edge.sy + edge.sh <= 600);
});

test("only known fields about a pick are sent", () => {
  const p = pointedOf({ ...BOXES[1], evil: "x" }, "index.html", { file: "index.html", line: 8 });
  assert.deepEqual(p, { page: "index.html", box: [100, 200, 120, 40], tag: "a", text: "Book a table", selector: "#bk", id: "bk", role: "button", file: "index.html", line: 8 });
  assert.equal(pointedOf({ area: true, box: [1, 2, 3, 4], text: "no" }, "p").text, undefined);
});

test("only team files and apps on this computer can be pointed at", () => {
  assert.equal(pointAddress("bubsfiles://localhost/"), "files:/index.html");
  assert.equal(pointAddress("http://bubsfiles.localhost/site/a%20b.html?x=1"), "files:/site/a b.html");
  assert.equal(pointAddress("http://127.0.0.1:5173/menu"), "http://127.0.0.1:5173/menu");
  assert.equal(pointAddress("http://localhost:3000"), "http://localhost:3000");
  assert.equal(pointAddress("https://example.com/"), null);
  assert.equal(pointAddress("http://localhost.evil.com/"), null);
});

test("the note under the box gives count and cost, or says the AI can't see", () => {
  assert.equal(picNote(0), "");
  assert.match(picNote(2, { tokens: 1600, usd_per_call: 0.0048 }, { sees: true }), /^2 pictures, about 1,600 tokens .*\$0\.0048/);
  assert.match(picNote(1, null, { sees: false }), /only the words/);
  assert.equal(cantSee({ sees: true }, 1), "");
  assert.equal(cantSee({ sees: false, model: "DeepSeek V4 Flash" }, 0), "");
  assert.match(cantSee({ sees: false, model: "DeepSeek V4 Flash" }, 1), /^DeepSeek V4 Flash can't look at pictures/);
});

test("big pictures shrink to the long edge, keeping their shape", () => {
  assert.deepEqual(fitSize(3136, 1000), { w: 1568, h: 500, scaled: true });
  assert.deepEqual(fitSize(400, 300), { w: 400, h: 300, scaled: false });
});
