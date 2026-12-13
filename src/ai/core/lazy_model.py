"""A stand-in for the program's model that loads it on first use."""
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string using a given key and optional keyword arguments.

    :param key: The translation key to look up.
    :param kwargs: Optional keyword arguments to format into the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"core.lazy_model.{key}", **kwargs)


class LazyModel:
    """
    Stands for the program's model until something uses it: the first attribute read (e.g.
    ``chat``) loads it through ``load``. Attribute writes reach the real model too.
    """

    def __init__(self, load):
        """
        Initializes the LazyModel wrapper.

        :param load: A callable function that returns the actual model instance.
        """
        object.__setattr__(self, "_load", load)

    def _model(self):
        """
        Loads and returns the actual model instance.

        :raises RuntimeError: If the loaded model is None, indicating a memory or resource issue.
        :return: The instantiated model object.
        """
        model = self._load()
        if model is None:
            raise RuntimeError(_t("error.memory_not_found"))
        return model

    def __getattr__(self, name):
        """
        Intercepts attribute access. When an attribute is accessed, it loads the
        actual model and returns the requested attribute from it.

        :param name: The name of the attribute being accessed.
        :return: The value of the requested attribute from the underlying model.
        """
        return getattr(self._model(), name)

    def __setattr__(self, name, value):
        """
        Intercepts attribute assignment. When an attribute is set, it writes the
        value directly to the underlying model instance.

        :param name: The name of the attribute being set.
        :param value: The value to assign.
        """
        setattr(self._model(), name, value)

    def __bool__(self):
        """
        Allows the object to be evaluated in a boolean context.

        :return: Always True, as the model is assumed to be loadable.
        """
        return True