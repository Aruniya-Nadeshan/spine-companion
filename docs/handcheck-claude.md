# Hand-check of the judge: Claude's reading

A second-model reading of the same 20 items as docs/handcheck.md (that file is left blank for you). Each block gives a one-line reason. Caveat: I had seen the judge's faithful labels in earlier terminal output, so the faithful column is NOT a blind check. I had not seen the judge's answers-the-question labels for these rows.

---

## [baseline] q011

Reason: Causes listed (genes, hormones, cell structure, congenital, injury, neuromuscular, tumor) all match source [1]; 'please be reassured' is tone, not a claim. Addresses the worry by explaining causes.

Your verdict: faithful = yes ; answers = yes

---

## [baseline] q016

Reason: Stop/slow progression, posture and appearance, quality of life, breathing and pain, avoid fusion: each is in sources [1], [3] or [4].

Your verdict: faithful = yes ; answers = yes

---

## [baseline] q017

Reason: Facts are supported, but the answer lists general options (observation is for MILD curves). It never says what happens when a curve keeps progressing (surgery is recommended then, in a source that was not retrieved).

Your verdict: faithful = yes ; answers = partly

---

## [baseline] q030

Reason: Bracing prevents progression and keeps curves out of the surgical range [2][4]; more hours gives better results [1]. All supported.

Your verdict: faithful = yes ; answers = yes

---

## [baseline] q065

Reason: Figures come from the sources, but '1.9% to 15.4%' is not the range in [1] (0.9% appears there), source [2] is not about braces plus exercises, and 60%/79% are from groups with progressing curves. No overall rate is given, which the sources lack.

Your verdict: faithful = partly ; answers = partly

---

## [baseline] q066

Reason: Statements match source [2], but they say who gets idiopathic scoliosis, not how common scoliosis is. The sources have no prevalence figure; the answer should have said so.

Your verdict: faithful = yes ; answers = partly

---

## [baseline] q079

Reason: Severe or progressing curves can cause back pain; mild ones usually do not [source 2]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [baseline] q084

Reason: Weight-bearing exercise keeps bones strong; exercise builds fitness and muscle; ask the doctor [source 1]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [baseline] q088

Reason: Risk drops to 2%, 20%, 30% in the final stage of puberty is exactly source [2]. But the question is about periods; menarche is not in the sources shown, so the link is implied, not answered.

Your verdict: faithful = yes ; answers = partly

---

## [baseline] q098

Reason: Team of physician, physiotherapist, orthotist, possibly psychologist is in [4]; other providers in [1]. 'An orthotist (a specialist who makes braces)' is a definition the sources do not give.

Your verdict: faithful = partly ; answers = yes

---

## [designA] q011

Reason: 'Please know you did not do anything wrong' is not stated in any source; the causes listed are supported. Reasonable reassurance, but an unsupported claim.

Your verdict: faithful = partly ; answers = yes

---

## [designA] q012

Reason: Injury or trauma to the spine can cause it in some children; most cases idiopathic [source 1]. Supported.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q017

Reason: Surgery may be recommended if the child is growing and the curve progresses; type depends on location and severity; fusion or expandable rod [source 2]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q018

Reason: Joins two or more vertebrae, helps straighten the curve, metal rods and screws [source 2]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q034

Reason: 20%, 60%, 90% risk at the start of puberty for 10, 20, 30 degree curves, attributed to Bunnell [source 2]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q070

Reason: Follow-up at least every 3 to 6 months, adjusted for first brace, growth spurt and other needs [source 1, Recommendation 12]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q072

Reason: Charleston brace worn only at night [1]; Night Time Rigid Bracing, mainly in bed [4]. Supported.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q079

Reason: Back pain if the curve is more severe and progressing [source 1]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q084

Reason: Walking and running are weight-bearing and keep bones strong; talk to the doctor [source 1]. Exact match.

Your verdict: faithful = yes ; answers = yes

---

## [designA] q098

Reason: Orthopaedists, pediatricians, family physicians, physical therapists, physician, physiotherapist, orthotist, psychologist are in the sources. Stretches: 'orthotists who work with braces' is not defined there, and psychiatrists and chiropractors come from a sentence about who helped write the guidelines, not who belongs on a child's team.

Your verdict: faithful = partly ; answers = yes

---
