from enum import Enum, auto

class ContentStringType(Enum):
    LITERAL = auto()
    FILE = auto()
    SCRIPT = auto()
    
class ManualVariantType(Enum):
    SCHEME = auto()
    SIMPLE = auto()
    COMPLEX = auto()
    
class ManualLogType(Enum):
    GENERAL = auto()
    PROCESS = auto()
    SUCCESS = auto()
    FAILURE = auto()
    WARNING = auto()
