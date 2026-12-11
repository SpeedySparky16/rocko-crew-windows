# Legal team (general)
Five agents help you read, mark up and keep track of agreements: `legal-counsel` (advises), `legal-drafter` (your own paper),
`legal-redliner` (Word tracked changes on the other side's paper, with `legal/redline.py`), `legal-records` (the register and
deadlines), `legal-checker` (a second pair of eyes). Order: records, counsel, then drafter or redliner, then checker.

**They are not lawyers.** They flag problems and explain in plain words; you decide, and a licensed attorney reviews anything big.
Nothing is sent or signed by the agents. Your own records live in `legal/records/` (ignored by git so they never get published).
General clause notes: `topics/creator-agreements.md`.

Redline tool (standard library only): `python3 legal/redline.py paras in.docx`, then `apply`, `check`, `clean`. Set the author name at the top of the file.
