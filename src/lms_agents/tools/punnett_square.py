"""A single-locus Mendelian cross. Only the teacher key fills the offspring cells."""
import re


def valid_parents(visual: dict) -> bool:
    """Each parent contributes one of two alleles of the same gene."""
    parents = visual.get("parents")
    return (isinstance(parents, list) and len(parents) == 2
            and all(isinstance(pair, str) and re.fullmatch("[A-Za-z]{2}", pair) for pair in parents)
            and len(set("".join(parents).lower())) == 1)


def render_punnett_square(visual: dict) -> str:
    if not valid_parents(visual):
        return ""
    top, left = visual["parents"]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" class="punnett-square" width="184" height="164" '
           'viewBox="0 0 184 164" role="img" aria-label="Punnett square with parental alleles">'
           '<g fill="none" stroke="var(--t-text, #1c1917)" stroke-width="1.5">'
           '<rect x="40" y="32" width="136" height="120"/><path d="M108 32v120 M40 92h136"/></g>'
           '<g fill="var(--t-text, #1c1917)" font-size="20" font-family="sans-serif" text-anchor="middle">']
    column_centres = (74, 142)
    row_baselines = (69, 129)
    for x, allele in zip(column_centres, top):
        svg.append(f'<text x="{x}" y="24">{allele}</text>')
    for y, allele in zip(row_baselines, left):
        svg.append(f'<text x="22" y="{y}">{allele}</text>')
    if visual.get("reveal") is True:
        for y, row_allele in zip(row_baselines, left):
            for x, col_allele in zip(column_centres, top):
                genotype = "".join(sorted((row_allele, col_allele)))
                svg.append(f'<text x="{x}" y="{y}">{genotype}</text>')
    return "".join(svg) + "</g></svg>"
