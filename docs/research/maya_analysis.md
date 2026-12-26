# Maya product analysis

Research date: 2026-11-13  
Product: [ACM Platforms learning site](https://learn.acmplatforms.ai/)

## Observation boundary

The public homepage and `/demo` were observed in a fresh Chromium session with REA. Evidence IDs: homepage `ev_6f9bc705b06f0e407aa2ffa03285cf5bc385eba68778516b3e9b4f75cca1623b`; demo `ev_2cb330b3b0f2be6f236db8a392cd9f7ec75ca935f2db3cf001a0c6bfee251743`. Both captures were read-only public page visits; no account was created and no sign-in wall was bypassed.

The demo explicitly states: “This sandbox uses client-side mocks—no AWS credentials required.” It also says its demo session ID simulates context. Therefore, the demo establishes the advertised interaction design and visible controls, not production AI or cross-modal memory.

## Publicly described modalities and workflow

The homepage and demo describe one workspace with:

- **Text:** question input, sample prompts, step-by-step answers, markdown, and LaTeX.
- **Image:** upload homework photos/diagrams or try a sample worksheet archetype.
- **Draw:** sketch on a canvas and send a PNG for analysis.
- **Voice:** a scripted conversation preview, with captions and read-aloud described on the homepage.
- **Video:** capture a camera frame/still for a mock vision pass.

The demo presents the modalities as tabs and describes switching among them in any order. The homepage says the same thread should retain context across modalities, with an example of a sketch followed by a voice question. It also describes session history, transcripts, export, a dashboard, teacher tasks, and class analytics.

## Patterns useful for PCM

- Keep one problem thread as the unit of context; attach text, image, sketch, and voice turns to the same problem and source.
- Let learners choose the input channel, while showing which page/image/transcript the tutor is using.
- Preserve the original image/drawing and distinguish recognized symbols from confirmed symbols.
- Use a visible modality picker and explicit camera/microphone activation, not silent capture.
- Make session history useful for resuming a topic, but separate student records from copyrighted textbook assets.

## Limitations and unknowns

- The live `/demo` is a client-side mock. The cross-modal example was not validated against a production backend.
- The authenticated `/learn` workspace and actual upload, voice, video, retention, and teacher workflows were not examined.
- The homepage itself cautions that AI can make mistakes. Its safety, privacy, AWS Bedrock, and school-compliance statements are vendor claims, not independently audited.
- No specific model, database, orchestration, or internal architecture is inferred.

## Sources

- [Maya public homepage](https://learn.acmplatforms.ai/)
- [Maya interactive demo](https://learn.acmplatforms.ai/demo)
- [Maya public guide](https://learn.acmplatforms.ai/guide) (serves the same client application shell)
- REA public demo capture: `ev_2cb330b3b0f2be6f236db8a392cd9f7ec75ca935f2db3cf001a0c6bfee251743`
