# sf2utils, SoundFont2 library
# Copyright (C) 2016  Olivier Jolly
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import argparse
import audioop
import logging
import sys
import wave

import io
import os
import six as six
import struct
from collections import namedtuple

from sf2utils.riffparser import RiffParser, ensure_chunk_size, from_cstr

__date__ = '2016-01-07'
__updated__ = '2016-01-07'
__author__ = 'olivier@pcedev.com'


class Sf2Gen(object):
    OPER_START_ADDR_OFFSET = 0
    OPER_END_ADDR_OFFSET = 1
    OPER_START_LOOP_ADDR_OFFSET = 2
    OPER_END_LOOP_ADDR_OFFSET = 3
    OPER_START_ADDR_COARSE_OFFSET = 4
    OPER_MOD_LFO_TO_PITCH = 5
    OPER_VIB_LFO_TO_PITCH = 6
    OPER_MOD_ENV_TO_PITCH = 7
    OPER_INITIAL_FILTER_CUTOFF = 8
    OPER_INITIAL_FILTER_Q = 9
    OPER_MOD_LFO_TO_FILTER_CUTOFF = 10
    OPER_MOD_ENV_TO_FILTER_CUTOFF = 11
    OPER_END_ADDR_COARSE_OFFSET = 12
    OPER_MOD_LFO_TO_VOLUME = 13
    OPER_CHORUS_EFFECTS_SEND = 15
    OPER_REVERB_EFFECTS_SEND = 16
    OPER_PAN = 17
    OPER_DELAY_MOD_LFO = 21
    OPER_FREQ_MOD_LFO = 22
    OPER_DELAY_VIB_LFO = 23
    OPER_FREQ_VIB_LFO = 24
    OPER_DELAY_MOD_ENV = 25
    OPER_ATTACK_MOD_ENV = 26
    OPER_HOLD_MOD_ENV = 27
    OPER_DECAY_MOD_ENV = 28
    OPER_SUSTAIN_MOD_ENV = 29
    OPER_RELEASE_MOD_ENV = 30
    OPER_DELAY_VOL_ENV = 33
    OPER_ATTACK_VOL_ENV = 34
    OPER_HOLD_VOL_ENV = 35
    OPER_DECAY_VOL_ENV = 36
    OPER_SUSTAIN_VOL_ENV = 37
    OPER_RELEASE_VOL_ENV = 38
    OPER_KEYNUM_TO_VOL_ENV_HOLD = 39
    OPER_KEYNUM_TO_VOL_ENV_DECAY = 40
    OPER_INSTRUMENT = 41
    OPER_KEY_RANGE = 43
    OPER_VEL_RANGE = 44
    OPER_START_LOOP_ADDR_COARSE_OFFSET = 45
    OPER_INITIAL_ATTENUATION = 48
    OPER_END_LOOP_ADDR_COARSE_OFFSET = 50
    OPER_COARSE_TUNE = 51
    OPER_FINE_TUNE = 52
    OPER_SAMPLE_ID = 53
    OPER_SAMPLE_MODES = 54
    OPER_SCALE_TUNING = 56
    OPER_EXCLUSIVE_CLASS = 57
    OPER_OVERRIDING_ROOT_KEY = 58

    def __init__(self, gen_header):
        self.oper = gen_header.oper
        self.amount = gen_header.amount

    @property
    def word(self):
        return self.amount

    @property
    def short(self):
        return struct.unpack('h', struct.pack('H', self.amount))[0]

    @property
    def amount_hi_byte(self):
        return struct.unpack('bb', struct.pack('H', self.amount))[1]

    @property
    def amount_lo_byte(self):
        return struct.unpack('bb', struct.pack('H', self.amount))[0]

    @property
    def amount_as_sorted_range(self):
        return sorted(struct.unpack('bb', struct.pack('H', self.amount)))

    @property
    def amount_as_bytes(self):
        return struct.unpack('bb', struct.pack('H', self.amount))

    @property
    def sample_loop(self):
        return self.amount_lo_byte & 1 != 0

    @property
    def sample_loop_on_noteoff(self):
        return self.amount_lo_byte & 2 != 0

    @property
    def coarse_offset(self):
        return 32768 * self.short

    @property
    def pan(self):
        return self.short / 10.

    @property
    def send_amount(self):
        return self.word / 10.

    @property
    def attenuation(self):
        """return the attenuation in Bells"""
        return self.word / 100.

    @property
    def absolute_cents(self):
        return 8.176 * 2 ** (self.short / 1200.)

    @property
    def positive_attenuation(self):
        """return the attenuation in Bell (negative values are considered 0)"""
        return max(0, self.short / 100.)

    @property
    def cents(self):
        return 2 ** (self.short / 1200.)

    @property
    def sustain_decrease(self):
        return min(1000, self.word)

    # noinspection PyTypeChecker
    def pretty_print(self, prefix=u''):
        if self.oper == self.OPER_START_ADDR_OFFSET:
            return prefix + "sample start offset {}".format(self.short)
        elif self.oper == self.OPER_END_ADDR_OFFSET:
            return prefix + "sample end offset {}".format(self.short)
        elif self.oper == self.OPER_START_LOOP_ADDR_OFFSET:
            return prefix + "sample loop start offset {}".format(self.short)
        elif self.oper == self.OPER_END_LOOP_ADDR_OFFSET:
            return prefix + "sample loop end offset {}".format(self.short)
        elif self.oper == self.OPER_START_ADDR_COARSE_OFFSET:
            return prefix + "sample start offset (coarse) {}".format(self.coarse_offset)
        elif self.oper == self.OPER_MOD_LFO_TO_PITCH:
            return prefix + "modulation LFO influence on pitch {}%".format(self.cents)
        elif self.oper == self.OPER_VIB_LFO_TO_PITCH:
            return prefix + "modulation vibrato influence on pitch {}%".format(self.cents)
        elif self.oper == self.OPER_MOD_ENV_TO_PITCH:
            return prefix + "modulation envelope influence on pitch {}%".format(self.cents)
        elif self.oper == self.OPER_INITIAL_FILTER_CUTOFF:
            return prefix + "initial LP filter cutoff {}Hz".format(self.absolute_cents)
        elif self.oper == self.OPER_INITIAL_FILTER_Q:
            return prefix + "initial LP filter Q {}dB".format(self.attenuation * 10.)
        elif self.oper == self.OPER_MOD_LFO_TO_FILTER_CUTOFF:
            return prefix + "modulation LFO influence on LP filter cutoff {}".format(self.cents)
        elif self.oper == self.OPER_MOD_ENV_TO_FILTER_CUTOFF:
            return prefix + "modulation envelope influence on LP filter cutoff {}".format(self.cents)
        elif self.oper == self.OPER_END_ADDR_COARSE_OFFSET:
            return prefix + "sample end offset (coarse) {}".format(self.coarse_offset)
        elif self.oper == self.OPER_MOD_LFO_TO_VOLUME:
            return prefix + "modulation LFO influence on volume {}dB".format(self.attenuation * 10.)
        elif self.oper == self.OPER_CHORUS_EFFECTS_SEND:
            return prefix + "chorus send {:.4}%".format(self.send_amount)
        elif self.oper == self.OPER_REVERB_EFFECTS_SEND:
            return prefix + "reverb send {:.4}%".format(self.send_amount)
        elif self.oper == self.OPER_PAN:
            return prefix + "pan {:1}%".format(self.pan)
        elif self.oper == self.OPER_DELAY_MOD_LFO:
            return prefix + "modulation LFO delay {:.4}s".format(self.cents)
        elif self.oper == self.OPER_FREQ_MOD_LFO:
            return prefix + "modulation LFO triangular period {:.4}Hz".format(self.absolute_cents)
        elif self.oper == self.OPER_DELAY_VIB_LFO:
            return prefix + "vibrato LFO delay {:.4}s".format(self.cents)
        elif self.oper == self.OPER_FREQ_VIB_LFO:
            return prefix + "vibrato LFO triangular period {:.4}Hz".format(self.absolute_cents)
        elif self.oper == self.OPER_DELAY_MOD_ENV:
            return prefix + "delay modulation envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_ATTACK_MOD_ENV:
            return prefix + "attack modulation envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_HOLD_MOD_ENV:
            return prefix + "hold modulation envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_DECAY_MOD_ENV:
            return prefix + "decay modulation envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_SUSTAIN_MOD_ENV:
            return prefix + "sustain modulation decrease {}%".format(self.sustain_decrease)
        elif self.oper == self.OPER_RELEASE_MOD_ENV:
            return prefix + "release modulation envelope {}%".format(self.cents)
        elif self.oper == self.OPER_DELAY_VOL_ENV:
            return prefix + "delay volume envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_ATTACK_VOL_ENV:
            return prefix + "attack volume envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_HOLD_VOL_ENV:
            return prefix + "hold volume envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_DECAY_VOL_ENV:
            return prefix + "decay volume envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_SUSTAIN_VOL_ENV:
            return prefix + "sustain decrease {:.4}dB".format(self.positive_attenuation * 10.)
        elif self.oper == self.OPER_RELEASE_VOL_ENV:
            return prefix + "release volume envelope {:.4}s".format(self.cents)
        elif self.oper == self.OPER_KEYNUM_TO_VOL_ENV_HOLD:
            return prefix + "MIDI key influence on hold volume envelope {}s per key number".format(self.cents)
        elif self.oper == self.OPER_KEYNUM_TO_VOL_ENV_DECAY:
            return prefix + "MIDI key influence on decay volume envelope {}s per key number".format(self.cents)
        elif self.oper == self.OPER_INSTRUMENT:
            return prefix + "instrument #{}".format(self.word)
        elif self.oper == self.OPER_KEY_RANGE:
            return prefix + "key range [{}, {}]".format(*self.amount_as_sorted_range)
        elif self.oper == self.OPER_VEL_RANGE:
            return prefix + "velocity range [{}, {}]".format(*self.amount_as_sorted_range)
        elif self.oper == self.OPER_START_LOOP_ADDR_COARSE_OFFSET:
            return prefix + "sample start loop offset (coarse) {}".format(self.coarse_offset)
        elif self.oper == self.OPER_INITIAL_ATTENUATION:
            return prefix + "initial attenuation {:.4}dB".format(self.attenuation * 10.)
        elif self.oper == self.OPER_END_LOOP_ADDR_COARSE_OFFSET:
            return prefix + "sample end loop offset (coarse) {}".format(self.coarse_offset)
        elif self.oper == self.OPER_COARSE_TUNE:
            return prefix + "pitch offset {} semitone(s)".format(self.short)
        elif self.oper == self.OPER_FINE_TUNE:
            return prefix + "pitch offset {} cent(s)".format(self.short)
        elif self.oper == self.OPER_SAMPLE_ID:
            return prefix + "sample #{}".format(self.word)
        elif self.oper == self.OPER_SAMPLE_MODES:
            if self.sample_loop:
                if self.sample_loop_on_noteoff:
                    return prefix + "sample loop (even after note-off)"
                else:
                    return prefix + "sample loop (until note-off)"
            else:
                return prefix + "no sample loop"
        elif self.oper == self.OPER_SCALE_TUNING:
            return prefix + "MIDI key influence on pitch {}%".format(self.word)
        elif self.oper == self.OPER_EXCLUSIVE_CLASS:
            return prefix + "exclusive class {}".format(self.word)
        elif self.oper == self.OPER_OVERRIDING_ROOT_KEY:
            return prefix + "MIDI root key override {}".format(self.word)
        return prefix + self.__unicode__()

    def __unicode__(self):
        return u"Generator oper {0.oper} amount {0.amount}".format(self)

    def __repr__(self):
        return self.__unicode__()


class Sf2Mod(object):
    def __init__(self, mod_header):
        self.src_oper = mod_header.src_oper
        self.dest_oper = mod_header.dest_oper
        self.amount = mod_header.amount
        self.amount_src_oper = mod_header.amount_src_oper
        self.trans_oper = mod_header.trans_oper

    def build_link(self, parent_mods):
        """link mod if destination is another modulator"""
        # TODO indexing of destination mod is unclear and must be tested with an example
        if self.dest_oper & 0x8000:
            self.dest = parent_mods[self.dest_oper & 0x7FFF]

    def pretty_print(self, prefix=u''):
        return prefix + self.__unicode__()

    def __unicode__(self):
        return u"Modulation src oper {0.src_oper} dest oper {0.dest_oper} amount {0.amount} " \
               u"amount_src_oper {0.amount_src_oper} trans_oper {0.trans_oper}".format(self)

    def __repr__(self):
        return self.__unicode__()


class search_gen(object):
    def __init__(self, tag):
        self.tag = tag

    def __call__(self, func):
        def inner(bag):
            try:
                return func(bag, bag[self.tag])
            except KeyError:
                return None

        return inner


class Sf2Bag(object):
    def __init__(self, hydra_header, idx, parent, hydra_bag_name, hydra_mod_name, hydra_gen_name):
        bag_header = hydra_header[hydra_bag_name][idx]

        self.idx = idx
        self.mod_idx = bag_header.mod
        self.gen_idx = bag_header.gen

        self.mod_size = hydra_header[hydra_bag_name][idx + 1].mod - self.mod_idx
        self.gen_size = hydra_header[hydra_bag_name][idx + 1].gen - self.gen_idx

        self.mods = self.build_mods(hydra_header, hydra_mod_name)
        self.gens = self.build_gens(hydra_header, hydra_gen_name)

        self.parent = parent

    def build_mods(self, hydra_header, hydra_mod_name):
        return [Sf2Mod(mod_header) for mod_header in
                hydra_header[hydra_mod_name][self.mod_idx:self.mod_idx + self.mod_size]]

    def build_gens(self, hydra_header, hydra_gen_name):
        return {gen_header.oper: Sf2Gen(gen_header) for gen_header in
                hydra_header[hydra_gen_name][self.gen_idx:self.gen_idx + self.gen_size]}

    @property
    def unused_gens(self):
        result = set()
        for gen in six.itervalues(self.gens):
            if not getattr(gen, 'consumed', False):
                result.add(gen)
        return result

    @property
    @search_gen(Sf2Gen.OPER_INSTRUMENT)
    def instrument(self, gen):
        return self.parent.sf2parser.instruments[gen.word]

    @property
    @search_gen(Sf2Gen.OPER_KEY_RANGE)
    def key_range(self, gen):
        return gen.amount_as_sorted_range

    @property
    @search_gen(Sf2Gen.OPER_VEL_RANGE)
    def velocity_range(self, gen):
        return gen.amount_as_sorted_range

    @property
    @search_gen(Sf2Gen.OPER_SAMPLE_ID)
    def sample(self, gen):
        return self.parent.sf2parser.samples[gen.word]

    @property
    @search_gen(Sf2Gen.OPER_SAMPLE_MODES)
    def sample_loop(self, gen):
        return gen.sample_loop

    @property
    @search_gen(Sf2Gen.OPER_SAMPLE_MODES)
    def sample_loop_on_noteoff(self, gen):
        return gen.sample_loop_on_noteoff

    @property
    @search_gen(Sf2Gen.OPER_PAN)
    def pan(self, gen):
        return max(-0.5, min(0.5, gen.pan))

    @property
    @search_gen(Sf2Gen.OPER_REVERB_EFFECTS_SEND)
    def reverb_send(self, gen):
        return gen.send_amount

    @property
    @search_gen(Sf2Gen.OPER_CHORUS_EFFECTS_SEND)
    def chorus_send(self, gen):
        return gen.send_amount

    @property
    @search_gen(Sf2Gen.OPER_COARSE_TUNE)
    def tuning(self, gen):
        return gen.short

    @property
    @search_gen(Sf2Gen.OPER_FINE_TUNE)
    def fine_tuning(self, gen):
        return gen.short

    @property
    @search_gen(Sf2Gen.OPER_RELEASE_VOL_ENV)
    def volume_envelope_release(self, gen):
        return gen.cents

    @property
    @search_gen(Sf2Gen.OPER_OVERRIDING_ROOT_KEY)
    def base_note(self, gen):
        return gen.word

    @property
    @search_gen(Sf2Gen.OPER_INITIAL_FILTER_CUTOFF)
    def lp_cutoff(self, gen):
        return gen.absolute_cents

    @property
    def cooked_loop_start(self):
        try:
            result = self.sample.start_loop
        except AttributeError:
            result = 0

        try:
            result += self[Sf2Gen.OPER_START_LOOP_ADDR_OFFSET].short
        except KeyError:
            pass

        try:
            result += self[Sf2Gen.OPER_START_LOOP_ADDR_COARSE_OFFSET].short * 32768
        except KeyError:
            pass

        return result

    @property
    def cooked_loop_end(self):
        try:
            result = self.sample.end_loop
        except AttributeError:
            result = 0

        try:
            result += self[Sf2Gen.OPER_END_LOOP_ADDR_OFFSET].short
        except KeyError:
            pass

        try:
            result += self[Sf2Gen.OPER_END_LOOP_ADDR_COARSE_OFFSET].short * 32768
        except KeyError:
            pass

        return result

    def __getitem__(self, item):
        try:
            gen = self.gens[item]
            gen.consumed = True
            return gen
        except KeyError as e:
            raise e

    def pretty_print(self, prefix=u''):
        return u"\n".join([prefix + self.__unicode__()] +
                          [mod.pretty_print(prefix + u'\t') for mod in self.mods] +
                          [gen.pretty_print(prefix + u'\t') for gen in six.itervalues(self.gens)])

    def __unicode__(self):
        return u"Bag #{0.idx}, {0.mod_size} modulator(s) from {0.mod_idx}, " \
               u"{0.gen_size} generator(s) from {0.gen_idx}".format(self)

    def __repr__(self):
        return self.__unicode__()


class Sf2Instrument(object):
    SENTINEL_NAME = "EOI"

    def __init__(self, hydra_header, idx, sf2parser):
        instrument_header = hydra_header['Inst'][idx]

        self.name = from_cstr(instrument_header.name)

        # don't process the sentinel item
        if self.name == self.SENTINEL_NAME:
            return

        self.hydra_header = hydra_header

        self.bag_idx = instrument_header.bag
        self.bag_size = hydra_header['Inst'][idx + 1].bag - self.bag_idx

        self.bags = self.build_bags()

        self.sf2parser = sf2parser

    def build_bags(self):
        return [Sf2Bag(self.hydra_header, idx, self, 'Ibag', 'Imod', 'Igen') for idx in
                range(self.bag_idx, self.bag_idx + self.bag_size)]

    def pretty_print(self, prefix=u''):
        return u"\n".join([prefix + self.__unicode__()] +
                          [bag.pretty_print(prefix + u'\t') for bag in self.bags if self.bags])

    def is_sentinel(self):
        return self.name == self.SENTINEL_NAME

    def __unicode__(self):
        if self.is_sentinel():
            return u"Instrument EOI"

        return u"Instrument {0.name} {0.bag_size} bag(s) from {0.bag_idx}".format(self)

    def __repr__(self):
        return self.__unicode__()


class Sf2Preset(object):
    def __init__(self, hydra_header, idx, sf2parser):
        preset_header = hydra_header['Phdr'][idx]

        self.name = from_cstr(preset_header.name)

        # don't process the sentinel item
        if self.name == 'EOP':
            self.bags = []
            return

        self.hydra_header = hydra_header

        self.preset = preset_header.preset
        self.bank = preset_header.bank

        self.bag_idx = preset_header.bag
        self.bag_size = hydra_header['Phdr'][idx + 1].bag - self.bag_idx

        if self.bank > 128:
            logging.warning("Bag %s has invalid bank number (%d while expected <= 128)", self.name, self.bank)

        self.bags = self.build_bags()

        self.sf2parser = sf2parser

    def build_bags(self):
        return [Sf2Bag(self.hydra_header, idx, self, 'Pbag', 'Pmod', 'Pgen') for idx in
                range(self.bag_idx, self.bag_idx + self.bag_size)]

    @property
    def gens(self):
        for bag in self.bags:
            for gen in bag.gens:
                yield gen

    @property
    def instruments(self):
        if len(self.bags) <= 0:
            yield None, None, None
        else:
            for bag in self.bags:
                yield bag.instrument

    def pretty_print(self, prefix=u''):
        return u"\n".join([prefix + self.__unicode__()] +
                          [bag.pretty_print(prefix + u'\t') for bag in self.bags if self.bags] +
                          [prefix + "\tkeys: {0}\tvels: {1}\n{2}".format(bag.key_range or "ALL",
                                                                         bag.velocity_range or "ALL",
                                                                         bag.instrument.pretty_print(prefix + u'\t')
                                                                         if bag.instrument else "No Instrument") for
                           bag in self.bags])

    def __unicode__(self):
        if self.name == "EOP":
            return "Preset EOP"

        return u"Preset[{0.bank:03}:{0.preset:03}] {0.name} {0.bag_size} bag(s) from #{0.bag_idx}".format(self)

    def __repr__(self):
        return self.__unicode__()


class Sf2Sample(object):
    DEFAULT_PITCH = 60
    UNPITCHED_PITCH = 255
    INVALID_LOW_PITCH = 128
    INVALID_HIGH_PITCH = 254

    CHANNEL_MONO = 1
    CHANNEL_RIGHT = 2
    CHANNEL_LEFT = 4
    CHANNEL_MASK = 0x07

    def __init__(self, sample_header, smpl_offset, sm24_offset, sf2parser):
        self.name = from_cstr(sample_header.sample_name)

        # don't process the sentinel sample
        if self.name == 'EOS':
            return

        self.smpl_offset = smpl_offset
        self.sm24_offset = sm24_offset
        self.sf2parser = sf2parser

        self.start = sample_header.start
        self.end = sample_header.end
        self.start_loop = sample_header.start_loop - self.start
        self.end_loop = sample_header.end_loop - self.start
        self.sample_rate = sample_header.sample_rate
        self.original_pitch = sample_header.original_pitch
        self.pitch_correction = sample_header.pitch_correction
        self.in_rom = sample_header.sample_type & 0x8000

        self.sample_type = sample_header.sample_type & Sf2Sample.CHANNEL_MASK
        if self.sample_type == 0:
            logging.warning("Sample %s has unspecified mono/stereo type", self.name)

        if self.is_mono:
            self.sample_link = None
        else:
            self.sample_link = sample_header.sample_link

        if self.end < self.start + 48:
            logging.warning("Sample %s is too small (%d sample(s) while expected minimum is 48)", self.name,
                            self.end - self.start)

        if self.start_loop < 7:
            logging.warning("Sample %s has loop starting too early", self.name)

        if self.end_loop < 31:
            logging.warning("Sample %s has loop too short", self.name)

        if self.end_loop > self.end - 7:
            logging.warning("Sample %s has loop ending too late", self.name)

        if Sf2Sample.INVALID_LOW_PITCH <= self.original_pitch <= Sf2Sample.INVALID_HIGH_PITCH:
            logging.warning("Sample %s has invalid original pitch (%d while forbidden range is [%d, %d])",
                            self.name, self.original_pitch, Sf2Sample.INVALID_LOW_PITCH,
                            Sf2Sample.INVALID_HIGH_PITCH)
            self.original_pitch = Sf2Sample.DEFAULT_PITCH

        # make unpitched samples back to the default pitch
        if self.original_pitch == Sf2Sample.UNPITCHED_PITCH:
            self.original_pitch = Sf2Sample.DEFAULT_PITCH

    @property
    def is_mono(self):
        return self.sample_type & Sf2Sample.CHANNEL_MONO

    @property
    def is_left(self):
        return self.sample_type & Sf2Sample.CHANNEL_LEFT

    @property
    def duration(self):
        return self.end - self.start

    @property
    def loop_duration(self):
        return self.end_loop - self.start_loop

    @property
    def raw_sample_data(self):
        """return native endian linear buffer of samples (as expected by python wavfile)"""

        higher_part = self.sf2parser.read(self.duration * 2, pos=self.smpl_offset + self.start * 2)

        # soundfont smpl samples are packed as 16bits little endian, switch order if our system is big endian
        if sys.byteorder == 'big':
            higher_part = audioop.byteswap(higher_part, 2)

        # in 16bits only, return the top 16bits
        if self.sm24_offset is None:
            return higher_part

        # else read the complementary 8bits
        lower_part = self.sf2parser.read(self.duration, pos=self.sm24_offset + self.start)

        # and merge the result
        result = bytearray(self.duration * 3)
        for idx in range(self.duration):
            result[idx * 3: idx * + 1] = higher_part[idx * 2: idx * 2 + 1]
            result[idx * 3 + 2] = lower_part[idx]

        return result

    @property
    def sample_width(self):
        if self.sm24_offset is not None:
            return 3
        return 2

    def export(self, file):

        if self.smpl_offset is None:
            raise ValueError('no SMPL section found in Soundfont file, aborting sample export')

        with wave.open(file, 'w') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(self.sample_width)
            wav_file.setframerate(self.sample_rate)
            wav_file.writeframes(self.raw_sample_data)

    def __unicode__(self):

        if self.name == 'EOS':
            return u"Sample EOS"

        result = u"Sample {0.name} at {0.start} + {0.duration} (loop at {0.start_loop} + {0.loop_duration}) " \
                 u"sampled at {0.sample_rate}Hz "

        if self.pitch_correction:
            result += u"replay correction {0.pitch_correction} cent(s) "

        if self.original_pitch != Sf2Sample.DEFAULT_PITCH:
            result += u"original pitch {0.original_pitch} "

        if self.is_mono:
            result += u"MONO"
        else:
            if self.is_left:
                result += u"LEFT"
            else:
                result += u"RIGHT"

            if self.sample_link:
                result += u" linked to sample {0.sample_link}"
        return result.format(self)

    def __repr__(self):
        return self.__unicode__()


class Sf2Info(object):
    def __init__(self, raw_info):
        super(Sf2Info, self).__init__()

        # mandatory fields
        self.version = raw_info[b'ifil']
        self.sound_engine = from_cstr(raw_info[b'isng'])
        self.bank_name = from_cstr(raw_info[b'INAM'])

        # optional fields
        self.rom_name = from_cstr(raw_info.get(b'irom'))
        self.rom_version = raw_info.get(b'iver')
        self.creation_date = from_cstr(raw_info.get(b'ICRD'))
        self.designers = from_cstr(raw_info.get(b'IENG'))
        self.intended_product = from_cstr(raw_info.get(b'IPRD'))
        self.copyright = from_cstr(raw_info.get(b'ICOP'))
        self.comments = from_cstr(raw_info.get(b'ICMT'))
        self.tool = from_cstr(raw_info.get(b'ISFT'))

    def __unicode__(self):
        result = u"Version: {0.version}\nSound engine: {0.sound_engine}\nBank name: {0.bank_name}\n"
        if self.rom_name is not None:
            result += u"Rom name: {0.rom_name}\n"
        if self.rom_version is not None:
            result += u"Rom version: {0.rom_version}\n"
        if self.creation_date is not None:
            result += u"Creation date: {0.creation_date}\n"
        if self.designers is not None:
            result += u"Sound designers and engineers: {0.designers}\n"
        if self.intended_product is not None:
            result += u"Intended product: {0.intended_product}\n"
        if self.copyright is not None:
            result += u"Copyright: {0.copyright}\n"
        if self.comments is not None:
            result += u"Comments: {0.comments}\n"
        if self.tool is not None:
            result += u"Tool: {0.tool}"
        return result.format(self)

    def __repr__(self):
        return self.__unicode__()


class Sf2Root(object):
    def __init__(self, info, sdta, pdta):
        self.info = info
        self.sdta = sdta
        self.pdta = pdta


class Sf2File(RiffParser):
    # Preset structures
    Phdr = namedtuple('Phdr', ['name', 'preset', 'bank', 'bag', 'library', 'genre', 'morphology'])
    Pbag = namedtuple('Pbag', ['gen', 'mod'])
    Pmod = namedtuple('Pmod', ['src_oper', 'dest_oper', 'amount', 'amount_src_oper', 'trans_oper'])
    Pgen = namedtuple('Pgen', ['oper', 'amount'])

    # Instrument structures
    Inst = namedtuple('Inst', ['name', 'bag'])
    Ibag = namedtuple('Ibag', ['gen', 'mod'])
    Imod = namedtuple('Imod', ['src_oper', 'dest_oper', 'amount', 'amount_src_oper', 'trans_oper'])
    Igen = namedtuple('Igen', ['oper', 'amount'])

    # Sample structure
    Shdr = namedtuple('Shdr',
                      ['sample_name', 'start', 'end', 'start_loop', 'end_loop', 'sample_rate', 'original_pitch',
                       'pitch_correction', 'sample_link', 'sample_type'])

    def __init__(self, sf2_file):
        super(Sf2File, self).__init__(sf2_file)
        self._instruments = None
        self._presets = None
        self._samples = None
        self._info = None
        self._raw = self.parse_next_chunk()
        self.simplify_tree()

    @property
    def instruments(self):
        if self._instruments is None:
            self._instruments = self.build_instruments()
        return self._instruments

    @property
    def presets(self):
        if self._presets is None:
            self._presets = self.build_presets()
        return self._presets

    @property
    def samples(self):
        if self._samples is None:
            self._samples = self.build_samples()
        return self._samples

    @property
    def info(self):
        if self._info is None:
            self._info = self.build_info()
        return self._info

    @property
    def raw(self):
        return self._raw

    def build_instruments(self):
        return [Sf2Instrument(self._raw.pdta, idx, self) for idx in range(len(self._raw.pdta['Inst']))]

    def build_presets(self):
        return [Sf2Preset(self._raw.pdta, idx, self) for idx in range(len(self._raw.pdta['Phdr']))]

    def build_samples(self):
        return [Sf2Sample(sample_header, self._raw.smpl_offset, self._raw.sm24_offset, self) for sample_header
                in self._raw.pdta['Shdr']]

    def build_info(self):
        return Sf2Info(self._raw.info)

    def simplify_tree(self):
        """simplify raw tree"""

        if len(self._raw) == 0:
            raise ValueError("Empty soundfont file")
        if len(self.raw) > 1:
            logging.warning("Multiple soundfont roots, using first one")
        self._raw = self._raw[0]

        # INFO section

        if len(self._raw.info) == 0:
            raise ValueError("No INFO section")
        if len(self._raw.info) > 1:
            logging.warning("Multiple INFO section, using first one")
        self._raw.info = self._raw.info[0]

        # SDTA section

        if len(self._raw.sdta) == 0:
            raise ValueError("No SDTA section")
        if len(self._raw.sdta) > 1:
            logging.warning("Multiple SDTA section, using first one")
        self._raw.sdta = self._raw.sdta[0]

        if len(self._raw.sdta) == 0:
            raise ValueError("No inside SDTA section")
        if len(self._raw.sdta) > 1:
            logging.warning("Multiple inside SDTA section, using first one")
        self._raw.sdta = self._raw.sdta[0]

        self._raw.smpl_offset = self._raw.sdta.get('smpl_offset')
        self._raw.sm24_offset = self._raw.sdta.get('sm24_offset')

        # PDTA section

        if len(self._raw.pdta) == 0:
            raise ValueError("No PDTA section")
        if len(self._raw.pdta) > 1:
            logging.warning("Multiple PDTA section, using first one")
        self._raw.pdta = self._raw.pdta[0]

        self._raw.pdta = {
            self.extract_type_from_list(subsection): subsection for subsection in self._raw.pdta if subsection
            }

    def extract_type_from_list(self, subsection):
        return type(subsection[0]).__name__

    # low level riff parsers

    @ensure_chunk_size(4)
    def parse_version_chunk(self, chunk_id):
        major, minor = struct.unpack(r'<HH', self.read(4))
        return chunk_id, "{:.2}".format(major + minor / 100.)

    def parse_sfbk_chunk(self, chunk_id):
        info_list = self.parse_next_chunk()
        sdta_list = self.parse_next_chunk()
        pdta_list = self.parse_next_chunk()
        return Sf2Root(info=info_list, sdta=sdta_list, pdta=pdta_list)

    def parse_smpl_chunk(self, chunk_id):
        chunk_size = self.parse_chunk_size()
        # keep track of smpl_offset
        smpl_offset = self.tell()
        self.seek(chunk_size, io.SEEK_CUR)
        return {'smpl_offset': smpl_offset}

    def parse_sm24_chunk(self, chunk_id):
        chunk_size = self.parse_chunk_size()
        # keep track of sm24_offset
        sm24_offset = self.tell()
        self.seek(chunk_size, io.SEEK_CUR)
        return {'sm24_offset': sm24_offset}

    def parse_phdr_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Phdr, 38, r'<20sHHHIII')

    def parse_pbag_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Pbag, 4, r'<HH')

    def parse_pmod_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Pmod, 10, r'<HHHHH')

    def parse_pgen_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Pgen, 4, r'<HH')

    def parse_inst_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Inst, 22, r'<20sH')

    def parse_ibag_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Ibag, 4, r'<HH')

    def parse_imod_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Imod, 10, r'<HHHHH')

    def parse_igen_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Igen, 4, r'<HH')

    def parse_shdr_chunk(self, chunk_id):
        return self.parse_sized_array(chunk_id, self.Shdr, 46, r'<20sIIIIIbBHH')

    parser_map = {
        b'RIFF': RiffParser.parse_riff_chunk,
        b'LIST': RiffParser.parse_riff_chunk,

        b'INFO': RiffParser.parse_fixed_array_chunk,
        b'ifil': parse_version_chunk,
        b'isng': RiffParser.parse_short_str_chunk,
        b'INAM': RiffParser.parse_short_str_chunk,
        b'irom': RiffParser.parse_short_str_chunk,
        b'iver': parse_version_chunk,
        b'ICRD': RiffParser.parse_short_str_chunk,
        b'IENG': RiffParser.parse_short_str_chunk,
        b'IPRD': RiffParser.parse_short_str_chunk,
        b'ICOP': RiffParser.parse_short_str_chunk,
        b'ICMT': RiffParser.parse_long_str_chunk,
        b'ISFT': RiffParser.parse_short_str_chunk,

        b'sdta': RiffParser.parse_fixed_array_chunk,
        b'pdta': RiffParser.parse_fixed_array_chunk,
    }

    def pretty_print(self, prefix=u''):
        return u"\n".join([self.info.__unicode__()] + [preset.pretty_print() for preset in self.presets])


def main(argv=None):
    program_name = os.path.basename(sys.argv[0])
    program_version = "v0.5"
    program_build_date = "%s" % __updated__

    program_version_string = '%%prog %s (%s)' % (program_version, program_build_date)
    program_longdesc = '''Parse sf2 file and display info about it'''
    program_license = "LGPL v3+ 2016 Olivier Jolly"

    if argv is None:
        argv = sys.argv[1:]

    try:
        parser = argparse.ArgumentParser(epilog=program_longdesc,
                                         description=program_license)
        parser.add_argument("-d", "--debug", dest="debug", action="store_true",
                            default=False,
                            help="debug parsing [default: %(default)s]")

        parser.add_argument("sf2_filename", help="input file in SoundFont2 format")

        # process options
        opts = parser.parse_args(argv)

    except Exception as e:
        indent = len(program_name) * " "
        sys.stderr.write(program_name + ": " + repr(e) + "\n")
        sys.stderr.write(indent + "  for help use --help")
        return 2

    if opts.debug:
        logging.root.setLevel(logging.DEBUG)
    else:
        logging.root.setLevel(logging.INFO)

    with open(opts.sf2_filename, "rb") as sf2_file:
        sf2 = Sf2File(sf2_file)

        print(sf2.pretty_print())

        # pprint.pprint(sf2.samples)
        # pprint.pprint(sf2.presets)
        # pprint.pprint(sf2.instruments)

    return 0


if __name__ == "__main__":
    sys.exit(main())
