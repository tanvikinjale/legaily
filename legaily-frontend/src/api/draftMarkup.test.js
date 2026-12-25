import { docToMarkup, markupToDoc } from "./draftMarkup";

const roundTrip = (markup) => docToMarkup(markupToDoc(markup));
const line = (markup) => markupToDoc(markup).content[0];

test("a template shows its formatting instead of the markers", () => {
  const doc = markupToDoc("==LEGAL NOTICE\n\n**Date:** 28/12/2004");

  expect(doc.content).toEqual([
    { type: "paragraph", attrs: { align: "center" }, content: [{ type: "text", text: "LEGAL NOTICE" }] },
    { type: "paragraph", attrs: { align: "left" } },
    {
      type: "paragraph",
      attrs: { align: "left" },
      content: [
        { type: "text", text: "Date:", marks: [{ type: "bold" }] },
        { type: "text", text: " 28/12/2004" },
      ],
    },
  ]);
});

test.each([
  "==LEGAL NOTICE==",
  "**Date:** 28/12/2004",
  "one\n\n\ntwo",
  "__under **both**__ plain",
  "==BAIL APPLICATION No. ______ of [YEAR]==",
  "[NAME]" + " ".repeat(44) + "... Petitioner",
  "**LANDLORD**" + " ".repeat(48) + "**TENANT**",
  " ".repeat(40) + "**DEPONENT**",
  "        Flat 3, indented",
  "धारा 138 **₹500**",
  "",
])("%j is stored unchanged", (markup) => {
  expect(roundTrip(markup)).toBe(markup);
});

test("right-aligned and split lines are recognised", () => {
  expect(line(" ".repeat(60) + "DEPONENT").attrs.align).toBe("right");
  expect(line("[NAME]" + " ".repeat(20) + "... Petitioner").content[1].type).toBe("gap");
  // Too long for the right side: the export leaves it alone, so we do too.
  expect(line("1." + " ".repeat(10) + "x".repeat(80)).content).toHaveLength(1);
});

test("an empty centred line, and an underlined blank, don't leave stray markers", () => {
  const underline = [{ type: "underline" }];
  expect(docToMarkup({ content: [{ type: "paragraph", attrs: { align: "center" } }] })).toBe("");
  expect(
    docToMarkup({
      content: [{ type: "paragraph", content: [{ type: "text", text: "____", marks: underline }] }],
    })
  ).toBe("____");
});
