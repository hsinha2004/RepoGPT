# -*- coding: utf-8 -*-
"""Preamble and style definitions for RepoGPT Major Project Report."""

def get_preamble():
    return r"""\documentclass[11pt,a4paper,oneside]{report}

% Page Geometry & Margins
\usepackage[a4paper,top=2.5cm,bottom=2.5cm,left=2.5cm,right=2.5cm,headheight=16pt]{geometry}

% Typography & Math
\usepackage{mathptmx}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{setspace}
\onehalfspacing

% Colors & Graphics
\usepackage[table,xcdraw]{xcolor}
\definecolor{upesnavy}{RGB}{26, 54, 93}
\definecolor{headerblue}{RGB}{30, 58, 138}
\definecolor{boxbg}{RGB}{245, 248, 252}
\definecolor{lightgray}{RGB}{245, 247, 250}
\definecolor{accentgreen}{RGB}{16, 149, 107}
\definecolor{accentred}{RGB}{220, 38, 38}
\definecolor{accentamber}{RGB}{217, 119, 6}
\usepackage{graphicx}
\usepackage{float}
\usepackage{enumitem}
\usepackage{caption}
\usepackage{subcaption}

% Tables & Booktabs
\usepackage{booktabs}
\usepackage{tabularx}
\usepackage{longtable}
\usepackage{multirow}
\usepackage{array}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}
\newcolumntype{C}[1]{>{\centering\arraybackslash}p{#1}}
\newcolumntype{R}[1]{>{\raggedleft\arraybackslash}p{#1}}

% Box Framing (for Problem Statements and Algorithms)
\usepackage[most]{tcolorbox}
\newtcolorbox{problembox}[1][]{
  enhanced,
  colback=boxbg,
  colframe=upesnavy,
  fonttitle=\bfseries\color{white},
  coltitle=white,
  title=Problem Statement,
  sharp corners=false,
  rounded corners=2pt,
  boxrule=0.8pt,
  titlerule=0.5pt,
  colbacktitle=upesnavy,
  top=6pt,bottom=6pt,left=8pt,right=8pt,
  #1
}

\newtcolorbox{algorithmbox}[2][]{
  enhanced,
  colback=boxbg,
  colframe=upesnavy,
  fonttitle=\bfseries\color{white},
  coltitle=white,
  title={#2},
  sharp corners=false,
  rounded corners=2pt,
  boxrule=0.8pt,
  titlerule=0.5pt,
  colbacktitle=upesnavy,
  top=6pt,bottom=6pt,left=8pt,right=8pt,
  #1
}

% TikZ Diagrams
\usepackage{tikz}
\usetikzlibrary{shapes.geometric,arrows.meta,positioning,fit,calc,backgrounds,matrix,shadows,decorations.pathreplacing}

% Headers & Footers
\usepackage{fancyhdr}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\textit{Project Report}}
\fancyhead[R]{\textit{RepoGPT}}
\fancyfoot[C]{Page \thepage}
\renewcommand{\headrulewidth}{0.4pt}
\renewcommand{\footrulewidth}{0pt}

% Section & Chapter Formatting
\usepackage{titlesec}
\titleformat{\chapter}[display]
  {\normalfont\bfseries}
  {\large CHAPTER \thechapter}
  {4pt}
  {\LARGE\uppercase}[\vspace{2pt}\hrule height 1pt\vspace{10pt}]
\titlespacing*{\chapter}{0pt}{-20pt}{18pt}

\titleformat{\section}
  {\normalfont\large\bfseries}{\thesection}{1em}{}
\titlespacing*{\section}{0pt}{12pt}{6pt}

\titleformat{\subsection}
  {\normalfont\normalsize\bfseries}{\thesubsection}{1em}{}
\titlespacing*{\subsection}{0pt}{10pt}{4pt}

% Hyperref
\usepackage[colorlinks=true,linkcolor=black,citecolor=black,urlcolor=blue]{hyperref}

% Wireframe fallback for screenshots
\newcommand{\screenpreview}[2]{%
  \begin{tikzpicture}
    \node[draw=gray!50, fill=gray!5, rounded corners=3pt, line width=0.8pt, minimum width=0.96\linewidth, minimum height=3.6cm, inner sep=6pt] (box) {
      \begin{minipage}{0.92\linewidth}
        \centering
        \textbf{\footnotesize #1}\\[4pt]
        {\scriptsize\color{darkgray} #2}
      \end{minipage}
    };
  \end{tikzpicture}%
}

\begin{document}
"""
