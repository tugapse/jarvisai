"""A stand-in for the program's model that loads it on first use."""


class LazyModel:
    """
    Stands for the program's model until something uses it: the first attribute read (e.g.
    ``chat``) loads it through ``load``. Attribute writes reach the real model too.
    """

    def __init__(self, load):
        object.__setattr__(self, "_load", load)

    def _model(self):
        model = self._load()
        if model is None:
            raise RuntimeError("No model loaded.")
        return model

    def __getattr__(self, name):
        return getattr(self._model(), name)

    def __setattr__(self, name, value):
        setattr(self._model(), name, value)

    def __bool__(self):
        return True
