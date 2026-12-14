"""Execute the finished image's dialog queue with stubbed IL2CPP GC handles."""
from tests import test_x86_cabin as machine
from packager.x86_dialog import SHOW, RETURN
import struct
import unittest


@unittest.skipUnless(machine.Uc and machine.LIB, 'requires integrated B19 x86 image and Unicorn')
class DialogTests(unittest.TestCase):
    def prepare(self, slide):
        runner = machine.CabinTests()
        runner.data = machine.Path(machine.LIB).read_bytes()
        u = runner.machine(slide)
        self.u, self.slide, self.word = u, slide, runner.word
        self.events = []
        self.refs = {}
        self.weak = set()
        self.fail_allocation = False
        self.stack = machine.STACK
        self.end = 0x400d000
        self.name = 0x400e000
        self.manager = 0x4002100
        u.mem_write(self.name,b'GeneralDialogContext\0')
        for p in (SHOW, RETURN):
            u.mem_write(slide+p,runner.data[p:p+16])
        for target in (0x29544a0,0x2953030,0x2953e60,0x2953e90,0x2953ec0,0x2953ef0):
            u.mem_write(slide+target,b'\xc3')
        def callback(uc,pc,size,opaque):
            off = pc-slide
            esp = uc.reg_read(machine.ESP)
            if off == SHOW+6:
                self.events.append(struct.unpack('<4I',uc.mem_read(esp+20,16)))
                return
            if off not in (0x29544a0,0x2953030,0x2953e60,0x2953e90,0x2953ec0,0x2953ef0):
                return
            arg = self.word(esp+4)
            if off == 0x29544a0:
                val = 100
            elif off == 0x2953030:
                val = self.name
            elif off in (0x2953e60,0x2953e90):
                val = max(self.refs,default=0)+1
                if self.fail_allocation and len(self.refs)==1:
                    val = 0
                else:
                    self.refs[val] = arg
                    if off == 0x2953e90:
                        self.weak.add(val)
            elif off == 0x2953ec0:
                val = self.refs[arg]
            else:
                self.weak.discard(arg)
                val = self.refs.pop(arg)
            uc.reg_write(machine.EAX,val)
        u.hook_add(machine.UC_HOOK_CODE,callback)
        # Run the original entry prologue, then replace only the engine body.
        u.mem_write(slide+SHOW+6,bytes.fromhex('5e5f5b5dc3'))

    def enqueue(self,ctx):
        self.u.mem_write(self.stack,struct.pack('<5I',self.end,self.manager,ctx,5,999))
        self.u.reg_write(machine.ESP,self.stack)
        self.u.emu_start(self.slide+SHOW,self.end,count=1500)
        self.assertEqual(self.u.reg_read(machine.ESP),self.stack+4)

    def drain(self,manager):
        self.word(manager+0x50,0x1234)
        self.word(self.stack+4,self.end)
        self.word(self.stack+8,manager)
        self.u.reg_write(machine.EBP,self.stack)
        self.u.reg_write(machine.ESP,self.stack-80)
        self.u.emu_start(self.slide+RETURN,self.end,count=2000)
        self.assertEqual(self.u.reg_read(machine.ESP),self.stack+8)

    def test_replay_in_order_once_for_matching_manager(self):
        for slide in (0,0x10000000):
            self.prepare(slide)
            for ctx in range(101,109):
                self.enqueue(ctx)
            self.assertEqual(len(self.refs),16)
            self.assertEqual(self.events,[])
            self.drain(self.manager+512)
            self.assertEqual(self.events,[])
            self.drain(self.manager)
            self.drain(self.manager)
            self.assertEqual(self.events,[(self.manager,c,5,999) for c in range(101,109)])
            self.assertEqual(self.refs,{})

    def test_collected_manager_reclaimed_before_enqueue(self):
        self.prepare(0)
        for ctx in range(101,109):
            self.enqueue(ctx)
        self.assertEqual(len(self.weak),8)
        for h in self.weak:
            if self.refs[h] == self.manager:
                self.refs[h] = 0
        self.manager += 512
        self.enqueue(110)
        self.assertEqual(len(self.refs),2)
        self.assertFalse(self.events)
        self.drain(self.manager)
        self.assertEqual(self.events,[(self.manager,110,5,999)])
        self.assertFalse(self.refs)

    def test_mixed_managers_preserve_order_and_reap_on_replay(self):
        self.prepare(0)
        first = self.manager
        self.enqueue(101)
        self.manager += 512
        self.enqueue(102)
        self.manager = first
        self.enqueue(103)
        self.drain(first+512)
        self.enqueue(104)
        self.drain(first)
        self.assertEqual([e[1] for e in self.events],[102,101,103,104])
        self.manager += 1024
        self.enqueue(105)
        self.assertEqual(self.weak,{1})
        self.refs[1] = 0
        self.drain(first)
        self.assertFalse(self.refs)
        self.assertEqual(len(self.events),4)

    def test_full_queue_or_failed_allocation_falls_through(self):
        self.prepare(0)
        self.fail_allocation = True
        self.enqueue(101)
        self.assertEqual(self.refs,{})
        self.fail_allocation = False
        for ctx in range(102,111):
            self.enqueue(ctx)
        self.assertEqual([e[1] for e in self.events],[101,110])
        self.drain(self.manager)
        self.assertEqual(self.refs,{})

    def test_unrelated_context_and_present_canvas_do_not_queue(self):
        self.prepare(0)
        self.u.mem_write(self.name,b'GeneralDialogContextExt\0')
        self.enqueue(102)
        self.u.mem_write(self.name,b'GeneralDialogContext\0')
        self.word(self.manager+0x50,42)
        self.enqueue(103)
        self.assertEqual([e[1] for e in self.events],[102,103])
        self.assertFalse(self.refs)

