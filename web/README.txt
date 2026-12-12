SPINE COMPANION — FRONTEND DEMO

Open index.html in a modern browser, or serve this folder with a local web server.

DESIGN
- Responsive healthcare dashboard inspired by clean healthcare SaaS and chatbot interfaces.
- Original Spine Companion logo, Ruby and Niya artwork, and supporting assets retained.
- Desktop sidebar navigation and compact mobile bottom navigation.
- Light/dark appearance, text-size preference, reduced-motion preference.

FEATURES
- Overview dashboard and scoliosis learning hub.
- Ask Ruby demo chat with suggested prompts and keyword-based educational replies.
- Save answers, browse local chat history, and remove saved items.
- Local demo profile and browser-only preferences.

IMPORTANT LIMITATIONS
- Ruby is a predefined, keyword-based frontend demo. It is not connected to an AI model, clinical system, database, or backend service.
- Profile name, saved answers, preferences, and chat history are stored only in the current browser using localStorage/sessionStorage. They are not synced to an account or server.
- Educational content is general information and is not a diagnosis or personal medical advice.

ASSETS
The original assets folder is retained. Google Fonts are loaded from Google Fonts when an internet connection is available; system sans-serif fallbacks are provided.


RAG-focused frontend additions (December 2026)
- Preserved the existing Overview/dashboard, Learning Hub, Ask Ruby, Saved Answers, Chat History and Settings experience.
- Added a Knowledge Base page describing the document/retrieval layer and an About page explaining the RAG pipeline.
- Added a dashboard feature block highlighting Retrieve -> Augment -> Generate.
- Added explicit source-citation integration guidance in Ask Ruby. Real retrieved documents, excerpts, relevance data and citations must come from the actual RAG backend; this frontend-only package does not fabricate them.
- The current browser preview still uses local sample responses. Connect the project backend/API to activate real RAG responses and source metadata.


Ruby character refresh (December 2026)
- Replaced the old spine-shaped Ruby artwork in the hero and Knowledge Base feature with the user-supplied "Robot Says Hi" Lottie animation.
- Added a new original cream/mint/coral robot portrait for Ruby's chat avatar.
- The Lottie animation is packaged locally at assets/ruby-wave.lottie and rendered using the dotLottie player component loaded from its CDN.
- The supplied Lottie provides the waving character motion. The new portrait is a static avatar image; it is not a rigged 3D model.
- Niya and the rest of the interface, navigation, content and demo behavior are unchanged.
- The page needs an internet connection to load the dotLottie player component from the CDN. The local animation file itself is packaged with the project.
