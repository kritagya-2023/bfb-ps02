(Draft, to be finalised before submission.) A graph-based fraud-ring detector for instant loan sign-ups. It resolves
when two applications are the same person (fuzzy Indian-name and DOB matching), links applications that share a
device, SIM, payout account or person, and scores each group on evidence any ring must leave behind: many people
paid into one account, one person behind many accounts, bursts of applications minutes apart, and chains where each
identifier is reused exactly twice. It discounts honest explanations such as families sharing a phone, joint
accounts and Common Service Centre terminals. Every flag comes with plain-language reasons for an analyst. Standard
library only, runs in under a second on 5,000 applications. AI disclosure: code written with Claude (Anthropic) under our direction and review; see README.
