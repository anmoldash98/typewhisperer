from pathlib import Path

import sherpa_onnx
import vocabulary

model = Path(__file__).resolve().parent / "models" / "parakeet"


class Recognizer:
    """Reuse the model across hint edits. Only switch decoders at an idle boundary."""
    def __init__(self, threads, settings):
        self.threads = threads
        self.hints = vocabulary.hints(settings)
        self.engine = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(model / "encoder.int8.onnx"),
            decoder=str(model / "decoder.int8.onnx"),
            joiner=str(model / "joiner.int8.onnx"),
            tokens=str(model / "tokens.txt"),
            model_type="nemo_transducer",
            num_threads=threads,
            decoding_method="modified_beam_search" if self.hints else "greedy_search",
            max_active_paths=2,
            hotwords_score=3.0,
        )

    def updated(self, settings):
        hints = vocabulary.hints(settings)
        if bool(hints) != bool(self.hints):
            return Recognizer(self.threads, settings)
        # Share the same native engine, but keep the old hints until the file is saved.
        import copy
        updated = copy.copy(self)
        updated.hints = hints
        return updated

    def create_stream(self):
        return self.engine.create_stream(self.hints)

    def decode_stream(self, stream):
        return self.engine.decode_stream(stream)


def load_recognizer(threads=4, settings=None):
    return Recognizer(threads, vocabulary.read() if settings is None else settings)
