"""First guess for the role of a player who takes a new place.

Testing every role at every place costs three to four times as many matches as testing one
role per place. So a lab can test the places first, each with one role, and the other roles
only where a place holds up: about as good a choice in simulations, with about 40% fewer matches.

Which role is tried first: the one the team-mate at the mirrored place plays, because tactics
that do well nearly always use pairs; otherwise the one that strong tactics use most at that
place. Each of five families of strong tactics, left out of the table in turn, has the table's
first role in about three places of four, against one of four by chance. That it wins more than
another role is not shown: in matches with randomly drawn roles the difference was +0.03 xG, 95%
range -0.02 to +0.08. The guess is a place to start, never a finding.

The duty follows from the role, and instructions stay as the player has them where the new
role allows them.
"""
import desktop_role_duty as role_duty

MIRROR = {**{side + 'R': side + 'L' for side in ('D', 'DC', 'WB', 'DM', 'M', 'MC', 'AM', 'AMC', 'ST')},
          **{side + 'L': side + 'R' for side in ('D', 'DC', 'WB', 'DM', 'M', 'MC', 'AM', 'AMC', 'ST')}}
# Phase: {kind of place: roles, most used first}. '+' is the left or right of several, '3' a back three.
USED = (
    {'D': ['PlaymakingWingBack', 'FullBack', 'WingBack'],
     'DC': ['BallPlayingCentreBack', 'AdvancedCentreBack', 'CentreBack'],
     'DC+3': ['BallPlayingCentreBack', 'OverlappingCentreBack', 'AdvancedCentreBack', 'CentreBack'],
     'WB': ['PlaymakingWingBack', 'WingBack', 'AdvancedWingBack'],
     'DM': ['DefensiveMidfielder', 'DeepLyingPlaymaker'],
     'M': ['Winger'],
     'MC': ['CentralMidfielder', 'ChannelMidfielder', 'AttackingMidfielder'],
     'MC+': ['CentralMidfielder', 'AttackingMidfielder', 'ChannelMidfielder'],
     'AM': ['Winger', 'InsideForward', 'InsideWinger'],
     'AMC': ['SecondStriker', 'AttackingMidfielder', 'AdvancedPlaymaker'],
     'AMC+': ['AttackingMidfielder', 'AdvancedPlaymaker', 'SecondStriker'],
     'ST': ['CentreForward', 'ChannelForward']},
    {'D': ['OPFullBack', 'OPPressingFullBack'],
     'DC': ['OPCentreBack', 'OPCoveringCentreBack'],
     'WB': ['OPWingBack'],
     'DM': ['OPDefensiveMidfielder', 'OPScreeningDefensiveMidfielder'],
     'M': ['OPTrackingWideMidfielder', 'OPWideMidfielder', 'OPWideOutletWideMidfielder'],
     'MC': ['OPPressingCentralMidfielder', 'OPCentralMidfielder', 'OPScreeningCentralMidfielder'],
     'AM': ['OPWideOutletWinger', 'OPWinger'],
     'AMC': ['OPAttackingMidfielder', 'OPCentralOutletAttackingMidfielder', 'OPTrackingAttackingMidfielder'],
     'AMC+': ['OPTrackingAttackingMidfielder', 'OPCentralOutletAttackingMidfielder', 'OPAttackingMidfielder'],
     'ST': ['OPCentreForward', 'OPTrackingCentreForward']})
UNSEEN = ({'AMC'}, {'MC', 'ST'})    # no strong tactic has a player there; the order is that of ordinary tactics
MATE, STRONG, USUAL = '与另一侧队友的角色相同', '强战术在此位置最常用的角色', '此位置的常用角色；强战术不使用此位置'


def _kinds(position, places):
    """The names a place may have in USED, most exact first."""
    centre = next((line for line in ('AMC', 'DC', 'DM', 'MC', 'ST') if position.startswith(line)), None)
    if centre is None:
        return [position[:-1]], position[:-1]
    names = [centre]
    if position[-1] in 'RL':
        names.insert(0, centre + '+')
        if centre == 'DC' and sum(place.startswith('DC') for place in places) >= 3:
            names.insert(0, 'DC+3')
    return names, centre


def ranked(app, cells, phase, slot, position):
    """Every role open to the player at ``position``, best guess first: [{'role', 'duty', 'reason'}].

    ``cells`` is the phase as it is; the other players stay where they are. Only the first has a reason.
    """
    shape = list(cells)
    shape[slot] = dict(shape[slot], position=position)
    allowed = app.role_options(shape, phase, position)
    names, line = _kinds(position, [cell['position'] for cell in shape])
    used = next(USED[phase][name] for name in names if name in USED[phase])
    order, reason = [role for role in used if role in allowed], USUAL if line in UNSEEN[phase] else STRONG
    mate = next((cell['role'] for cell in shape if cell['position'] == MIRROR.get(position)), None)
    if mate in allowed:
        order, reason = [mate] + [role for role in order if role != mate], MATE
    order += [role for role in allowed if role not in order]
    return [dict(role=role, duty=role_duty.of(role), **({'reason': reason} if not place else {}))
            for place, role in enumerate(order)]
