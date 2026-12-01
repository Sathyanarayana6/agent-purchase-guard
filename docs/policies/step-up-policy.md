# Step-up (cardholder confirmation) policy

A purchase goes to STEP_UP when the guard is not confident enough to approve it alone.
The cardholder confirms or rejects it in their app. Nothing is charged until they confirm.

## When step-up happens
- The fraud model score is between the step-up and decline thresholds (default 10% to 50%).
- The amount is above the cardholder's "confirm above" setting for agent purchases.
- The fraud model is unavailable and the amount is above the fallback amount (default $100).

## What to tell the cardholder
- Say which merchant, item, and amount the agent tried to buy.
- Say the main reasons in plain words (for example "first purchase at this merchant").
- If the purchase looks like what they asked the agent for, confirming is usually safe.
- If they did not ask for it, they should reject it and review the agent's permissions.

## Recommended actions
- Expected purchase, known merchant: confirm.
- Unexpected merchant or item: reject and review the agent's recent activity.
- Many step-ups in a short time: pause the agent until the cardholder has reviewed them.
