import { describe, expect, it } from "vitest";

import { texToBlocks } from "@/util/texToBlocks";

const lines = (source) => source.split("\n").map((text, i) => ({ n: i + 1, text }));

describe("texToBlocks", () => {
    it("reads only the document body, skipping the preamble", () => {
        const blocks = texToBlocks(
            lines(String.raw`\documentclass{article}
\usepackage{hyperref}
\begin{document}
Hello world
\end{document}
After the end`)
        );
        expect(blocks).toEqual([{ kind: "paragraph", text: "Hello world" }]);
    });

    it("reads the whole input when there is no document environment", () => {
        expect(texToBlocks(lines("Just text"))).toEqual([{ kind: "paragraph", text: "Just text" }]);
    });

    it("turns the centred header into a name then header lines", () => {
        const blocks = texToBlocks(
            lines(String.raw`\begin{document}
\begin{center}
{\Huge Test User}
Springfield \textbullet{} user@example.com
\end{center}
\end{document}`)
        );
        expect(blocks).toEqual([
            { kind: "name", text: "Test User" },
            { kind: "headerLine", text: "Springfield · user@example.com" },
        ]);
    });

    it("parses section, skill, cert and degree rows", () => {
        const blocks = texToBlocks(
            lines(String.raw`\section{Skills}
  \skillrow{Languages}{Python, Go}
\certrow{Cloud Practitioner}{Example Cloud}{2022}
\degreerow{BSc Computing}{Example University}{Springfield}{2010 -- 2014}`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Skills" },
            { kind: "skill", label: "Languages", value: "Python, Go" },
            { kind: "cert", name: "Cloud Practitioner", issuer: "Example Cloud", year: "2022" },
            {
                kind: "degree",
                degree: "BSc Computing",
                institution: "Example University",
                location: "Springfield",
                dates: "2010 – 2014",
            },
        ]);
    });

    it("attaches items to the most recent job", () => {
        const blocks = texToBlocks(
            lines(String.raw`\section{Experience}
\jobtitle{Engineer}{Example Corp}{2020 -- Present}
\begin{itemize}
  \item Built \textbf{things}
  \item Cut costs by 30\%
\end{itemize}
\jobtitle{Intern}{Acme Widgets}{2019}
\item Learned`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Experience" },
            {
                kind: "job",
                title: "Engineer",
                company: "Example Corp",
                dates: "2020 – Present",
                bullets: ["Built things", "Cut costs by 30%"],
            },
            { kind: "job", title: "Intern", company: "Acme Widgets", dates: "2019", bullets: ["Learned"] },
        ]);
    });

    it("renders an item with no job before it as a paragraph", () => {
        expect(texToBlocks(lines(String.raw`\item Orphan bullet`))).toEqual([
            { kind: "paragraph", text: "Orphan bullet" },
        ]);
    });

    it("skips blank lines and bare environment markers", () => {
        expect(
            texToBlocks(
                lines(String.raw`

\begin{itemize}
\end{itemize}
   `)
            )
        ).toEqual([]);
    });

    it("drops lines that detex to nothing", () => {
        expect(texToBlocks(lines(String.raw`\vspace{4pt}
\hfill`))).toEqual([]);
    });

    it.each([
        [String.raw`A \& B`, "A & B"],
        [String.raw`100\% \$5 \#1 a\_b`, "100% $5 #1 a_b"],
        [String.raw`x\textemdash{}y`, "x—y"],
        [String.raw`x\textendash{}y`, "x–y"],
        [String.raw`a\textasciitilde{}b`, "a~b"],
        [String.raw`\textbf{Bold} \emph{it}`, "Bold it"],
        [String.raw`spaced    out`, "spaced out"],
        [String.raw`2019--2020`, "2019–2020"],
        [String.raw`gap\hspace*{1em}here`, "gaphere"],
    ])("detexes %s", (source, expected) => {
        expect(texToBlocks(lines(source))).toEqual([{ kind: "paragraph", text: expected }]);
    });

    it("keeps a literal backslash written as \\textbackslash{}", () => {
        expect(texToBlocks(lines(String.raw`a\textbackslash{}b`))).toEqual([{ kind: "paragraph", text: "a\\b" }]);
    });

    it("reads the same text even when a line was tailored", () => {
        const input = [
            { n: 1, text: String.raw`\section{Summary}` },
            { n: 2, text: "Engineer with Python", add: true, was: "Engineer" },
        ];
        expect(texToBlocks(input)).toEqual([
            { kind: "section", text: "Summary" },
            { kind: "paragraph", text: "Engineer with Python" },
        ]);
    });
});
