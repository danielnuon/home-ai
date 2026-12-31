# Waiting tasks stay visible in Brain (2026-12-31)

- The queue's list for Brain holds at most 600 tasks. With hundreds of finished branches waiting for
  review, some waiting tasks fell off it, so neither Brain nor Atlas could see them. Waiting tasks now
  come before tasks in review; the oldest reviews drop off first (jx4).
