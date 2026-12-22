# Retro: Moskovsky NPM site revision, 2026-12-22

One session, 14:49 to 16:44. Outcome: version 2 accepted, SINTEZ 0 errors. One version was rejected before it.

| Time | Quote | What happened | Cause | Follow-up |
|---|---|---|---|---|
| 16:33 | «кусты не должны пересекать навесы, не должны пересекать мусорки» | v006 shown with 2 186 plant faces through MAF and the fence; the defect was visible in the agent's own renders | verification-gap | covered by #2440 |
| 16:33 | «слишком сильно тайлится и вообще не читается, что это за материал» | the delivered 2 m repeat was kept without judging it | missing-rule | covered by #2440 |
| 15:20 | «окс правки не вносим» | the agent had proposed the building remarks as a second step | other | none |
| 16:01 | «Итоговым результатом … это архив, который ты подгрузишь в синтез-чекер» | the agent was finishing with a scene and an FBX; the end product had not been asked about at the start | wrong-assumption-not-checked | memory `npm-site-review-rules` |
| 15:41 | «Принимаю твои рекомендации и что ты построишь» | Gate 1 needs one exact word, the same question was asked twice | harness/permission-friction | covered by #2441 |
| 15:13 | none | reading bounding boxes of 5 232 nodes froze the user's open Max for 45 s | tool/MCP-failure | covered by #2442 |

Preferences stated: visualization first, DWG second, differences go to Artem; missing tools become issues; plants never cross MAF, lamps may stand in a hedge; hand-off is Blender with the ZIP loaded in SINTEZ.

Acceptances: 15:41 (plan and Gate 1), 16:44 (version 2); `experience-transfer` ran after the second.
