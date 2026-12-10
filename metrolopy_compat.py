"""
metrolopy_compat.py - SageMath compatibility layer for MetroloPy (1.1.x)

Load once after `import metrolopy` (e.g. from labreport.sage):

    load('.../metrolopy_compat.py')     # SageMath
    import metrolopy_compat             # plain Python also works

Two minimal patches, each applied at most once per session:

1. Sage numbers in gummy(...)
   The Sage preparser turns 20 into a Sage Integer whose numerator and
   denominator are methods, not properties as MetroloPy expects, so the
   gummy prints as "20{0.06}??" and g/3 fails.  The gummy constructor and
   the arithmetic operators (+ - * / **) now convert the value x, the
   uncertainty u and the other operand exactly to Python numbers:
   Integer -> int, Rational -> fractions.Fraction,
   RealNumber with <= 53 bits -> float (same precision).
   Python numbers and all other types are passed unchanged.

2. Unit conversion independent of factor order
   MetroloPy sorts the factors of a composite unit by unit.order; kg and m
   have the same order, so 'kg m s**-2' and 'm kg s**-2' became two
   different unit objects and only the second one converts to N.
   A composite unit with the same factors and exponents as an existing one
   is now the same object, so mm*gm and gm*mm both give a unit that
   converts to N.  A product of units does not depend on the order of its
   factors, so no value, uncertainty or correlation changes.
"""

import sys
import weakref
from fractions import Fraction

import metrolopy
try:
    from metrolopy._unit import _CompositeUnit
except ModuleNotFoundError:
    from metrolopy.unit import _CompositeUnit

# Use Sage types only inside a running Sage session; importing Sage here
# would have side effects in plain Python (e.g. it switches the mpmath backend).
if 'sage.rings.integer' in sys.modules:
    from sage.rings.integer import Integer as _SageInteger
    from sage.rings.rational import Rational as _SageRational
    from sage.rings.real_mpfr import RealNumber as _SageReal
else:  # plain Python: nothing to convert
    _SageInteger = _SageRational = _SageReal = None


def _sage_to_python(v):
    """Exact conversion of a Sage number to a Python number."""
    if _SageInteger is None:
        return v
    if isinstance(v, _SageInteger):
        return int(v)
    if isinstance(v, _SageRational):
        return Fraction(int(v.numerator()), int(v.denominator()))
    if isinstance(v, _SageReal) and v.prec() <= 53:
        return float(v)
    return v


# --- patch 1: Sage numbers in the gummy constructor -------------------------

if _SageInteger is not None and not getattr(metrolopy.gummy, '_sage_compat', False):
    _gummy_init = metrolopy.gummy.__init__

    def _gummy_init_sage(self, x, u=0, *args, **kwargs):
        _gummy_init(self, _sage_to_python(x), _sage_to_python(u), *args, **kwargs)

    _gummy_init_sage.__doc__ = _gummy_init.__doc__
    _gummy_init_sage.__wrapped__ = _gummy_init
    metrolopy.gummy.__init__ = _gummy_init_sage

    # the same conversion for the other operand, e.g. 2*g, g/3, g**2
    def _sage_operand(op):
        def wrapper(self, v):
            return op(self, _sage_to_python(v))
        wrapper.__name__ = op.__name__
        wrapper.__doc__ = op.__doc__
        wrapper.__wrapped__ = op
        return wrapper

    for _name in ('__add__', '__radd__', '__sub__', '__rsub__', '__mul__', '__rmul__',
                  '__truediv__', '__rtruediv__', '__pow__', '__rpow__'):
        setattr(metrolopy.gummy, _name, _sage_operand(getattr(metrolopy.gummy, _name)))

    metrolopy.gummy._sage_compat = True


# --- patch 2: composite units independent of factor order -------------------

if not getattr(_CompositeUnit, '_order_compat', False):
    _composite_new = _CompositeUnit.__new__
    _canonical = weakref.WeakValueDictionary()

    def _canonical_key(unit):
        return (type(unit),) + tuple(sorted(((id(u), e) for u, e in unit._units),
                                            key=lambda t: t[0]))

    # units that already exist (e.g. N = m kg s**-2) take precedence
    for _u in list(_CompositeUnit.living_units.values()):
        _canonical.setdefault(_canonical_key(_u), _u)

    def _composite_new_canonical(cls, ul):
        unit = _composite_new(cls, ul)
        if not isinstance(unit, _CompositeUnit):  # one or a single unit
            return unit
        return _canonical.setdefault(_canonical_key(unit), unit)

    _CompositeUnit.__new__ = staticmethod(_composite_new_canonical)
    _CompositeUnit._order_compat = True
