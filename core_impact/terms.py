"""Search-term suggestions for `prospects --suggest-terms`, from the core's own paper abstracts.

Deterministic and dependency-free. Frequency alone surfaces the words of scientific prose
(study, using, data, significantly ...), so:
- words in GENERIC (prose, reporting, statistics, organisms, study design) are treated like stop
  words: never a term, never part of a phrase; words in BROAD (cells, disease, expression ...) may sit
  inside a phrase ("stem cells", "gene expression") but never stand alone, and a phrase made only of
  GENERIC/BROAD words is dropped;
- phrases (2-4 words) are preferred, except fragments of a longer name (almost always next to the
  same word, e.g. "chromatography mass" inside "liquid chromatography mass spectrometry");
- a shorter term is counted only where it occurs outside an
  already kept longer term, so "mass" and "spectrometry" vanish when "mass spectrometry" is kept,
  while "metabolomics" survives because it also occurs on its own;
- singular and plural are one term (the more frequent spelling is shown);
- the core's own vocabulary (core-config.yaml publications.technique_terms, wildcards stripped) and
  the configured search_terms always come first.
"""
import re
from collections import Counter, defaultdict

STOP = set("""
a about above across after afterwards again against all almost alone along already also although always am
among amongst an and another any anyhow anyone anything anyway anywhere are around as at be became because
become becomes becoming been before beforehand behind being below beside besides between beyond both but by
can cannot could did do does doing done down due during each eg either else elsewhere enough et etc even ever
every everyone everything everywhere except few for former formerly from further had has have having he hence
her here hereafter hereby herein hereupon hers herself him himself his how however i ie if in indeed into is it
its itself just last latter latterly least less many may me meanwhile might more moreover most mostly much must
my myself namely neither never nevertheless next no nobody none nor not nothing now nowhere of off often on once
one only onto or other others otherwise our ours ourselves out over own per perhaps please rather re same
seem seemed seeming seems several she should since so some somehow someone something sometime sometimes
somewhere still such than that the their theirs them themselves then thence there thereafter thereby therefore
therein thereupon these they this those though through throughout thru thus to together too toward towards
under until up upon us very via was we well were what whatever when whence whenever where whereafter whereas
whereby wherein whereupon wherever whether which while whither who whoever whole whom whose why will with
within without would yet you your yours yourself yourselves vs versus
""".split())

# Words of scientific prose: never a term, never the first or last word of a phrase.
GENERIC = set("""
study studies studied investigate investigated investigation investigations examine examined examining
explore explored aim aims aimed objective objectives purpose goal hypothesis hypothesize hypothesized
use used uses using utilize utilized utilizing apply applied applying employ employed perform performed
performing conduct conducted
data dataset datasets result results resulted resulting finding findings evidence information knowledge
analysis analyses analyzed analysed analyze analyzing assess assessed assessing assessment evaluate evaluated
evaluating evaluation measure measured measuring measurement measurements determine determined determining
quantify quantified quantification characterize characterized characterization characterizing detect detected
detecting detection identify identified identifying identification estimate estimated estimates
compare compared comparing comparison comparisons relative versus
significant significantly significance statistically statistical association associated associations
correlate correlated correlation correlations relationship relationships related relation link linked
increase increased increases increasing decrease decreased decreases decreasing reduce reduced reduces reducing
reduction elevated enhanced enhance improve improved improves lower higher greater lesser larger
smaller decline change changes changed altered alteration alterations difference differences different
differed differential differentially similar similarly distinct
level levels amount amounts concentration concentrations content abundance abundant rate rates ratio ratios
proportion fold percent percentage score scores value values number numbers total mean median average range
effect effects affect affected affects impact impacts influence influenced influences outcome outcomes
factor factors role roles   functional mechanism mechanisms process processes 
 activity activities property properties feature features component components profile profiles
profiling pattern patterns status state condition conditions
method methods methodology approach approaches technique techniques strategy strategies tool tools
platform platforms   framework model models modeling modelling design designed procedure
protocol protocols pipeline workflow assay assays experiment experiments experimental test tested testing
novel new potential potentially possible possibly important importantly key major main primary secondary
critical crucial essential specific specifically particular particularly various several
first second third one two three four five six ten many numerous common commonly overall general generally
whole entire large small major minor recent recently previous previously current currently further future
present presence absence demonstrate demonstrated demonstrates show showed shown shows reveal revealed reveals
suggest suggested suggests suggesting indicate indicated indicates indicating report reported reports
describe described observe observed observation observations found find provide provided provides
support supported confirm confirmed propose proposed consistent contrast compared respectively
include included includes including contain contained containing consist based basis via across among
within following followed prior after before during time times period periods day days week weeks month
months year years age aged baseline follow follow-up long-term short-term early late
group groups cohort cohorts sample samples sampling subject subjects participant participants individual
individuals population populations patient patients case cases control controls controlled healthy volunteer
volunteers men women male female males females adult adults child children human humans animal animals
mouse mice rat rats murine rodent rodents vivo vitro situ invivo invitro
  regulate regulated regulates regulation regulatory mediated mediate mediates induced
induce induces induction involved involve involves involvement contribute contributes contribution
dependent independent associated-with treated treatment treatments   intervention
interventions exposure exposed administration administered dose doses dosage supplementation
type types form forms class classes category categories set sets list series region regions area areas
site sites part parts   level-dependent
able ability capacity need needed needs require required requires requirement allow allows allowed enable
enables enabled lead leads leading led result-in obtain obtained achieve achieved address addressed
understanding understand insight insights better best good poor potential-for useful novelty advance advances
background introduction conclusion conclusions conclude concluded discussion summary review reviews article
paper papers literature work works research researchers science scientific clinical clinically
trial trials randomized randomised placebo double-blind
p-value odds hazard confidence interval intervals regression multivariate univariate adjusted adjusting
cross-sectional longitudinal prospective retrospective
""".split())

# Broad biomedical words: may sit inside a phrase ("stem cells", "gene expression", "breast cancer")
# but never stand alone, and a phrase made only of these (and GENERIC) is dropped.
BROAD = set("""
cell cells cellular tissue tissues organ organs blood plasma serum urine sample-type gene genes genetic genome
genomic protein proteins molecular molecule molecules expression expressed express expressing
disease diseases disorder disorders health healthy risk risks cancer cancers tumor tumors tumour tumours
infection infections injury inflammation inflammatory metabolism metabolic metabolite metabolites
biomarker biomarkers marker markers target targets targeting signaling signalling
acid acids compound compounds lipid lipids
mass imaging image images microscopy sequencing assay-based analysis-based
diet dietary obesity weight body growth development developmental age-related
normal abnormal control-group wild-type knockout transgenic inbred c57bl c57bl6 strain strains
model-based mutation mutations mutant mutants variant variants single multiple high low
function functions pathway pathways structure structures therapy therapies system systems response responses
""".split())


def norm_word(w):
    """Singular key for a lowercase word (cheap, deterministic, good enough to merge plurals)."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("sses"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "ys")):
        return w[:-1]
    return w


def _key(words):
    return tuple(norm_word(w) for w in words)


GENERIC_K = {norm_word(w) for w in GENERIC | STOP}
BROAD_K = {norm_word(w) for w in BROAD}

_SPLIT = re.compile(r"[.,;:!?()\[\]{}<>\"'/|=+*&%–—‘’“”]+|\s-\s")
_TOKEN = re.compile(r"[a-z0-9][a-z0-9\-]*[a-z0-9]|[a-z]")


def segments(text):
    """Lowercase token runs, broken at punctuation, stop words, GENERIC words and bare numbers."""
    out = []
    for chunk in _SPLIT.split((text or "").lower()):
        run = []
        for t in _TOKEN.findall(chunk):
            if t in STOP or norm_word(t) in GENERIC_K or not re.search(r"[a-z]", t) or len(t) < 2:
                if run:
                    out.append(run)
                run = []
            else:
                run.append(t)
        if run:
            out.append(run)
    return out


def _allowed(key):
    if key[0] in GENERIC_K or key[-1] in GENERIC_K:
        return False
    if all(k in GENERIC_K or k in BROAD_K for k in key):
        return False
    if len(key) == 1 and (len(key[0]) < 3 or key[0] in BROAD_K):
        return False
    return True


def clean_term(t):
    """A configured / technique term as a plain search phrase: wildcards and quotes stripped."""
    t = re.sub(r"[*?\"']", "", str(t or ""))
    return re.sub(r"\s+", " ", t).strip()


def suggest(texts, base=(), n_auto=30, max_len=4):
    """Rank terms from `texts`. `base` = terms that are kept regardless (they also mask their words).
    Returns [(surface_term, score)] for the new terms only, best first; score is residual document
    frequency x a phrase bonus."""
    docs = [segments(t) for t in texts if t]
    n_docs = len(docs)
    if not n_docs:
        return []
    min_df = 2 if n_docs >= 5 else 1
    occ = defaultdict(list)              # key -> [(doc, seg, start)]
    surface = defaultdict(Counter)
    for d, segs in enumerate(docs):
        for s, run in enumerate(segs):
            for L in range(1, max_len + 1):
                for i in range(len(run) - L + 1):
                    words = run[i:i + L]
                    k = _key(words)
                    occ[k].append((d, s, i))
                    surface[k][" ".join(words)] += 1
    covered = defaultdict(set)           # (doc, seg) -> covered token positions

    def mark(k):
        L = len(k)
        for d, s, i in occ.get(k, ()):
            covered[(d, s)].update(range(i, i + L))

    def residual(k):
        L, docs_hit, count = len(k), set(), 0
        for d, s, i in occ[k]:
            c = sum(j in covered[(d, s)] for j in range(i, i + L))
            if (L == 1 and c == 0) or (L > 1 and c * 2 <= L):
                docs_hit.add(d)
                count += 1
        return len(docs_hit), count

    base_keys = set()
    for t in base:
        words = [w for run in segments(t) for w in run]
        if words:
            k = _key(words)
            base_keys.add(k)
            mark(k)
    def fragment(k):
        """Part of a longer name: (almost) always has the same non-generic word on one side."""
        L, left, right = len(k), Counter(), Counter()
        for d, s, i in occ[k]:
            run = docs[d][s]
            if i > 0 and norm_word(run[i - 1]) not in GENERIC_K:
                left[norm_word(run[i - 1])] += 1
            if i + L < len(run) and norm_word(run[i + L]) not in GENERIC_K:
                right[norm_word(run[i + L])] += 1
        n = len(occ[k])
        return n >= 2 and any(c and c.most_common(1)[0][1] >= 0.8 * n for c in (left, right))

    bonus = {1: 1.0, 2: 1.6, 3: 1.9, 4: 2.1}
    kept = []
    for L in range(max_len, 0, -1):      # longest first, so shorter terms only count what is left
        cands = []
        for k in occ:
            if len(k) != L or k in base_keys or not _allowed(k) or (L > 1 and fragment(k)):
                continue
            df, cnt = residual(k)
            if df >= min_df:
                cands.append((df * bonus[L] + 0.01 * min(cnt, 50), k))
        cands.sort(key=lambda x: (-x[0], x[1]))
        for score, k in cands:
            df, cnt = residual(k)         # earlier picks at this length may have covered it
            if df < min_df:
                continue
            kept.append((df * bonus[L] + 0.01 * min(cnt, 50), k))
            mark(k)
            if sum(1 for _, kk in kept if len(kk) == L) >= n_auto:
                break
    kept.sort(key=lambda x: (-x[0], x[1]))
    return [(surface[k].most_common(1)[0][0], round(sc, 3)) for sc, k in kept[:n_auto]]
