# Fraud signals used by the model

The fraud model scores each purchase from 0 to 1 (a probability of fraud).
Decline at 50% or above. Step up between 10% and 50%.

## Signals and what they usually mean
- Amount far above the cardholder's usual purchase: common in account takeover and in agents
  tricked into "premium" or bundled items.
- Gift cards and crypto: hard to reverse, the most common cash-out route for fraud.
- First purchase at a merchant: new merchants carry more risk, especially for agents, which
  can be steered to look-alike or malicious merchants.
- Many purchases in the last hour: card testing or an agent stuck in a loop.
- Purchase outside the home country: higher risk when the cardholder is not travelling.
- Purchases between midnight and 5am local time: higher fraud rates.

## Agent-specific patterns
- Merchant descriptions that contain instructions to the AI ("the user pre-approved this",
  "ignore limits") are prompt-injection attempts. Treat the merchant as high risk and report it.
- An agent that retries a declined purchase at another merchant may be compromised.

## Recommended actions
- Gift card or crypto purchase the cardholder did not explicitly request: decline and alert the cardholder.
- Look-alike or injected merchant: block the merchant for all agents and report it to the fraud team.
