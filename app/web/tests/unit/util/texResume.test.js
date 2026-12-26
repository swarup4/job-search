import { describe, expect, it } from "vitest";

import { texToResume } from "@/util/texResume";

const doc = (body) => String.raw`\documentclass{article}
\usepackage{xcolor}
\definecolor{accent}{HTML}{336699}
\begin{document}
${body}
\end{document}`;

describe("texToResume", () => {
    it("returns nothing for an empty document", () => {
        expect(texToResume(doc(""))).toEqual([]);
    });

    it("ignores the preamble and anything after the document", () => {
        const blocks = texToResume(String.raw`\title{Preamble}
\begin{document}
\section{Summary}
Body text
\end{document}
Trailing text`);
        expect(blocks).toEqual([
            { kind: "section", text: "Summary" },
            { kind: "paragraph", text: "Body text" },
        ]);
    });

    it("reads the header before the first section: name, headline, then contacts on one line", () => {
        const blocks = texToResume(
            doc(String.raw`\begin{center}
{\Huge\bfseries Test User}\\
{\large Platform Engineer}
\contactitem{\faEnvelope}{user@example.com} \contactitem{\faPhone}{555 0100}
\end{center}
\section{Summary}`)
        );
        expect(blocks).toEqual([
            { kind: "name", text: "Test User" },
            { kind: "headerLine", text: "Platform Engineer" },
            {
                kind: "contact",
                entries: [
                    { text: "user@example.com", icon: "faEnvelope" },
                    { text: "555 0100", icon: "faPhone" },
                ],
            },
            { kind: "section", text: "Summary" },
        ]);
    });

    it("splits icon-only contact lines on \\enspace", () => {
        const blocks = texToResume(
            doc(String.raw`Test User
{\faEnvelope\ user@example.com \enspace \faPhone\ 555 0100}
\section{Skills}`)
        );
        expect(blocks).toEqual([
            { kind: "name", text: "Test User" },
            {
                kind: "contact",
                entries: [
                    { text: "user@example.com", icon: "faEnvelope" },
                    { text: "555 0100", icon: "faPhone" },
                ],
            },
            { kind: "section", text: "Skills" },
        ]);
    });

    it("flushes the header at the end when the template has no section", () => {
        expect(texToResume(doc("Test User\nSpringfield"))).toEqual([
            { kind: "name", text: "Test User" },
            { kind: "headerLine", text: "Springfield" },
        ]);
    });

    it("accepts \\seclabel as a section heading", () => {
        expect(texToResume(doc(String.raw`\seclabel{Experience}`))).toEqual([
            { kind: "section", text: "Experience" },
        ]);
    });

    it("skips the drawn header band and reads the minipage header beside it", () => {
        const blocks = texToResume(
            doc(String.raw`\noindent\begin{tikzpicture}[remember picture, overlay]
  \fill[accent] (current page.north west) rectangle ([yshift=-1.15in]current page.north east);
\end{tikzpicture}
\vspace{0.18in}
\hspace{0.6in}\begin{minipage}{\dimexpr\paperwidth-1.2in\relax}
{\fontsize{22}{26}\bfseries\color{white} \MakeUppercase{Test User}}\\[3pt]
{\fontsize{10.5}{13}\color{white} Platform Engineer}\\[6pt]
{\color{white}\fontsize{9}{11}\selectfont
\contactitem{\faEnvelope}{user@example.com}\enspace
  \contactitem{\faMapMarker*}{Springfield}
}
\end{minipage}
\seclabel{Summary}`)
        );
        expect(blocks).toEqual([
            { kind: "name", text: "Test User" },
            { kind: "headerLine", text: "Platform Engineer" },
            {
                kind: "contact",
                entries: [
                    { text: "user@example.com", icon: "faEnvelope" },
                    { text: "Springfield", icon: "faMapMarker*" },
                ],
            },
            { kind: "section", text: "Summary" },
        ]);
    });

    it("keeps a section's icon and a contact's link, but only a web or mail address", () => {
        const blocks = texToResume(
            doc(String.raw`Test User
\contactitem{\faGithub}{\href{https://github.com/test\#a}{github.com/test}}
\contactitem{\faLink}{\href{javascript:alert(1)}{site}}
\section{\faUser\ Summary}`)
        );
        expect(blocks.slice(1)).toEqual([
            {
                kind: "contact",
                entries: [
                    { text: "github.com/test", icon: "faGithub", href: "https://github.com/test#a" },
                    { text: "site", icon: "faLink" },
                ],
            },
            { kind: "section", text: "Summary", icon: "faUser" },
        ]);
    });

    it("reads a four-argument \\jobtitle with bullets and projects", () => {
        const blocks = texToResume(
            doc(String.raw`\section{Experience}
\jobtitle{Engineer}{Example Corp}{2020 -- Present}{Springfield}
\begin{itemize}
\item Built the \textbf{platform}
\item Cut costs by 30\%
\end{itemize}
\projectlabel{Search revamp}
\begin{itemize}
\item Shipped faceted search
\end{itemize}`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Experience" },
            {
                kind: "job",
                title: "Engineer",
                company: "Example Corp",
                location: "Springfield",
                dates: "2020 – Present",
                bullets: ["Built the platform", "Cut costs by 30%"],
                projects: [{ name: "Search revamp", bullets: ["Shipped faceted search"] }],
            },
        ]);
    });

    it("reads a \\timelinerole spread over several lines as one role", () => {
        const blocks = texToResume(
            doc(String.raw`\section{Experience}
\timelinerole{Lead}{Acme Widgets}{2018 -- 2020}{%
  \item Led a team of five
  \item Migrated to Go
}`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Experience" },
            {
                kind: "job",
                title: "Lead",
                company: "Acme Widgets",
                location: "",
                dates: "2018 – 2020",
                bullets: ["Led a team of five", "Migrated to Go"],
                projects: [],
            },
        ]);
    });

    it("renders a project label outside any job as plain text", () => {
        expect(texToResume(doc(String.raw`\section{Projects}
\projectlabel{Orphan}`))).toEqual([
            { kind: "section", text: "Projects" },
            { kind: "paragraph", text: "Orphan" },
        ]);
    });

    it("reads education and certification rows", () => {
        const blocks = texToResume(
            doc(String.raw`\section{Education}
\educrow{BSc Computing}{Example University}{2010 -- 2014}
\section{Certifications}
\certrow{Cloud Practitioner}{Example Cloud}{2022}`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Education" },
            {
                kind: "degree",
                degree: "BSc Computing",
                institution: "Example University",
                location: "",
                dates: "2010 – 2014",
            },
            { kind: "section", text: "Certifications" },
            { kind: "cert", name: "Cloud Practitioner", issuer: "Example Cloud", year: "2022" },
        ]);
    });

    it("reads skill tags as pills", () => {
        expect(
            texToResume(doc(String.raw`\section{Skills}
\skilltag{Python}\ \skilltag{Go} \skilltag{C\#}`))
        ).toEqual([
            { kind: "section", text: "Skills" },
            { kind: "pills", items: ["Python", "Go", "C#"] },
        ]);
    });

    it("reads a tabularx skills grid one row per group", () => {
        const blocks = texToResume(
            doc(String.raw`\section{Skills}
{\small\renewcommand{\arraystretch}{1.3}
\begin{tabularx}{\linewidth}{XX}
Python, Go & Rust \\
R\&D & \\
\end{tabularx}}`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Skills" },
            { kind: "skill", cells: ["Python, Go", "Rust"] },
            { kind: "skill", cells: ["R&D", ""] },
        ]);
    });

    it("reads the skill rows, name and skills", () => {
        const blocks = texToResume(
            doc(String.raw`\section{Skills}
{\small\setlength{\arrayrulewidth}{2pt}\arrayrulecolor{white}%
\begin{tabularx}{\linewidth}{LR}
\skillrow{Data \& Messaging}{Redis, C\#}
\skillrow{AI}{MCP}
\end{tabularx}}`)
        );
        expect(blocks).toEqual([
            { kind: "section", text: "Skills" },
            { kind: "skillRow", name: "Data & Messaging", skills: "Redis, C#" },
            { kind: "skillRow", name: "AI", skills: "MCP" },
        ]);
    });

    it("renders bullets outside a job as paragraphs", () => {
        expect(
            texToResume(doc(String.raw`\section{Highlights}
\begin{itemize}
\item First
\item Second
\end{itemize}`))
        ).toEqual([
            { kind: "section", text: "Highlights" },
            { kind: "paragraph", text: "First" },
            { kind: "paragraph", text: "Second" },
        ]);
    });

    it("drops comments", () => {
        expect(texToResume(doc(String.raw`\section{Summary}
Visible % hidden note
% whole line comment`))).toEqual([
            { kind: "section", text: "Summary" },
            { kind: "paragraph", text: "Visible" },
        ]);
    });

    it.each([
        [String.raw`\href{https://example.com}{my site}`, "my site"],
        [String.raw`\textcolor{accent}{Coloured}`, "Coloured"],
        [String.raw`\color{accent}Plain`, "Plain"],
        [String.raw`\fontsize{10}{12}\selectfont Sized`, "Sized"],
        [String.raw`a\textperiodcentered{}b`, "a·b"],
        [String.raw`a\textbackslash{}b`, "a\\b"],
        [String.raw`a\textasciicircum{}b`, "a^b"],
        [String.raw`A \& B, 5\% \$`, "A & B, 5% $"],
        [String.raw`em---dash and en--dash`, "em—dash and en–dash"],
        ["say ``hi''", 'say "hi"'],
        [String.raw`one , two .`, "one, two."],
        [String.raw`\emph{kept} text`, "kept text"],
        [String.raw`line\\[3pt]next`, "line next"],
        [String.raw`\vspace{4pt}after`, "after"],
    ])("plain-texts %s", (source, expected) => {
        expect(texToResume(doc(String.raw`\section{S}
${source}`))).toEqual([
            { kind: "section", text: "S" },
            { kind: "paragraph", text: expected },
        ]);
    });

    it("ignores environment-only lines after the header", () => {
        expect(texToResume(doc(String.raw`\section{S}
\begin{minipage}{0.5\textwidth}
\end{minipage}`))).toEqual([{ kind: "section", text: "S" }]);
    });
});
