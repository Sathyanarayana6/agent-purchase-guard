# Agent purchase rules

Cardholders set limits for each AI agent that can spend on their card.

## Hard limits (always DECLINE when broken)
- Per-purchase limit: one purchase above this amount is declined.
- Daily limit: approved and confirmed agent purchases in a day cannot go above this total.
- Allowed categories: the agent can only buy in categories the cardholder allowed.
- Agent identity: the agent must be registered, sign each request, and be linked to this cardholder.

## Why these exist
Agents can be tricked by merchant text (prompt injection), can misread a request, or can loop
and buy repeatedly. Hard limits cap the damage whatever the agent decides.

## Splitting purchases
Splitting one large purchase into several smaller ones to get under the per-purchase limit is
treated as a violation. The daily limit still applies, and repeated purchases raise the fraud score.

## Recommended actions after a hard-limit decline
- Category not allowed: the cardholder can add the category in agent settings if they want it.
- Over the per-purchase or daily limit: the cardholder can buy it themselves or raise the limit.
- Agent identity failure: treat as a security incident; rotate the agent's secret.
