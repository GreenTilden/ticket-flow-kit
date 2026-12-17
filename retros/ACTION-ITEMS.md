# Action items

## Plain English

This is the follow-up list that retros produce. Lines are only ever added. When an item is done, its box is checked in place, and the line names the retro that closed it. Nothing is deleted, so you can always see where a piece of work came from.

---

Format, one item per line:
`- [ ] **AI-NN** · for: <ticket id, or any> · raised by: [<ID> retro](<ID>.md) · <what to do>`
A checked item adds ` · closed by: [<ID> retro](<ID>.md)` after "raised by". See the [glossary](../GLOSSARY.md#action-item).

- [x] **AI-01** · for: any · raised by: [TKT-101 retro](TKT-101.md) · closed by: [TKT-102 retro](TKT-102.md) · Keep one captured sample payload per flow in the ticket's `sources/`, so a mapping change shows up as a diff.
- [x] **AI-02** · for: TKT-103 · raised by: [TKT-102 retro](TKT-102.md) · closed by: [TKT-103 retro](TKT-103.md) · TKT-103's notes say the unit field is not the cause. Re-test that against a fresh warehouse sample before ruling it out.
- [ ] **AI-03** · for: TKT-108 · raised by: [TKT-104 retro](TKT-104.md) · Check whether the PO connector retries on its own under the flow's retry, the same stacking seen in TKT-104.
- [ ] **AI-04** · for: TKT-105 · raised by: [TKT-104 retro](TKT-104.md) · Ask whether catalog publish may skip one bad product instead of halting the batch.
- [ ] **AI-05** · for: any · raised by: [TKT-107 retro](TKT-107.md) · Run `q lint` on every artifact a ticket touches before closing it.
- [ ] **AI-06** · for: TKT-106 · raised by: [TKT-107 retro](TKT-107.md) · Ask for the current approver group per cost center; the flow keeps a fixed list.
