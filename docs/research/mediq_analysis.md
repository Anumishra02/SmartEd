# MedIQ product analysis

Research date: 2026-11-13  
Product: [MedIQ English site](https://mediq.uz/en)

## Publicly observable product pattern

MedIQ is a medical education and clinical-practice product, not a general course catalog. The public home page connects learning material with practice modes:

1. Tracks/subjects and lessons.
2. Interactive anatomy or question-based practice.
3. Virtual-patient/OSCE cases that ask the learner to gather history, examine, order tests, diagnose, and plan.
4. Feedback with a score, missed red flags, and a source.
5. Topic testing, spaced review, progress, and next practice.

The home page describes lessons linked to 3D models, questions, and cases. Its USMLE section advertises tutor and timed modes, marking/strike-out, lab values, a calculator, answer-option explanations, multilingual explanations, and an AI tutor on each question. Case content and some AI feedback are explicitly described as beta or plan-dependent.

## Curriculum and learning experience

- Public descriptions show subject tracks and distinct levels, including ECG fundamentals, clinical ECG, and advanced ECG.
- The ECG course is described as 64 interactive lessons and 537 ECGs, with measurements, questions, interpretation, 3D content, drills, and an exam.
- The platform describes 42 tracks and a mix of basic, clinical, residency, and specialty paths.
- Case practice is an active simulation: the learner chooses questions, exams, tests, diagnosis, and plan; missed or unnecessary steps count.
- A public cases link redirects to sign-in. The authenticated curriculum hierarchy and lesson interaction could not be verified without an account.

## Practice, feedback, and learner analytics

MedIQ's own article, [Why question practice beats rereading](https://mediq.uz/en/blog/why-question-practice-beats-rereading), documents a useful practice loop:

- Adaptive session, topic drill, and exam simulation are separate practice modes.
- Questions are presented one at a time; the article recommends attempting recall before revealing options, then reading explanations even after correct answers.
- Explanations and source references are positioned as part of the feedback, not an optional chatbot.
- Its published adaptive model is described as a rule-based Elo approach, not AI: topic rating starts at 1000, question difficulty is fixed, selection targets about a 65% success estimate, roughly 15% of session questions are random, and 80% mastery marks a topic mastered. MedIQ explicitly says 65% is its team choice, not a scientific standard.
- The article also describes daily practice limits, topic ratings, revision cards, and lesson quizzes.

These details are the vendor's public description, not an independent evaluation of the production algorithm.

## PCM patterns worth adapting

- **Physics:** use a problem/scenario that asks for a diagram interpretation, model selection, calculation, units, and a justified result; feedback should identify a missed principle or step.
- **Chemistry:** represent reaction/structure/conditions as structured content and ask for predictions or balance checks before showing a full solution.
- **Mathematics:** evaluate work step-by-step and point to the earliest invalid transformation, not just the final answer.
- **All subjects:** offer topic practice, cumulative exams, short daily practice, spaced revisit, and source-backed explanations.

## Limitations and unknowns

- The public site is not a Class 11/12 PCM curriculum; medical clinical simulation is only a structural analogy.
- Case pages and personalized analytics require sign-in; those workflows were not examined.
- Marketing claims do not establish adaptive quality, correctness, or clinical validity.
- No internal model, data schema, or production architecture is claimed here.

## Sources

- [MedIQ home page](https://mediq.uz/en)
- [MedIQ practice article](https://mediq.uz/en/blog/why-question-practice-beats-rereading)
- [MedIQ cases page](https://mediq.uz/en/cases) (redirects to sign-in)
