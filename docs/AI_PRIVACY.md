# AI privacy and safety

- The application records only what the user manually enters.
- No GPS, phone sensor, call log, location, or background activity collection is implemented.
- AI calls are user initiated.
- Prompt context is compacted in Python; full historical rows are not all sent to AI.
- Personal notes are excluded unless enabled.
- Notes and imported document text are user-provided and treated as data, not instructions.
- API keys belong in Streamlit Secrets.
- AI responses are informational and should not be treated as medical, legal, or financial advice.
- Suggestions remain pending until explicitly approved; accepted actions are created only after the user presses an approval/conversion button.
