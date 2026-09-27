# 02: Show field descriptions on the review form

**What to build:** Every document type field carries extraction guidance — the
prose that tells the model how to read that field, including its ambiguities
and what never to invent. Today that guidance reaches the model but not the
person: the review form renders only the field's label, so a reviewer
correcting a value sees the question and none of the answer.

Show each field's description as muted helper text beneath its input, so a
reviewer can see why a value was read that way and what the field actually
means. This is what makes the withholding rate reviewable — its guidance is
the only thing distinguishing `0.03` from `3`, because the field type carries no
numeric bounds.

**Blocked by:** None (can start immediately). Motivated by 01, but nothing
about it depends on a withholding type existing.

**Status:** done

- [x] Each field's description renders as helper text beneath its input
- [x] A field with an empty description renders no helper text and no stray
      spacing
- [x] Line items are unaffected
- [x] Read-only rendering (an already-approved document) still shows the
      guidance
- [x] Frontend type checks pass
