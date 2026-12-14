We built a fraud-ring detector for instant loan sign-ups. It decides when applications are the same person (fuzzy
Indian names, date of birth) and links applications sharing a phone, SIM or payout account. It scores each group with
written rules, discounting honest sharing such as families and village service-centre terminals. An offline ring
view shows each flagged ring and what its members share, in plain language. A generator with 14 attack families
backs the work, each assumption tied to a public source. It runs in 0.3 seconds per 5,000 applications. On the
families we designed for, it scores 90-99. Held out, it misses rings sharing no identifier and local recruiters, and
splits slow mule-account rings; our test set (81.7) includes them. Left out: learned weights, per-application
streaming, real data. Built with Claude Code (Anthropic) under our direction and review.
