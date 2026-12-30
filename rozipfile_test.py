#!/usr/bin/env python
"""
Tests for the rozipfile command line, using disposable archives.
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import rozipfile


class TestCommandLine(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix='rozipfile-')
        self.addCleanup(shutil.rmtree, self.directory)
        self.archive = os.path.join(self.directory, 'archive.zip')
        with zipfile.ZipFile(self.archive, 'w') as zh:
            zh.writestr('payload', b'keep this content')
        with open(self.archive, 'rb') as fh:
            self.original = fh.read()

    def run_cli(self, *args):
        tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rozipfile.py')
        process = subprocess.Popen([sys.executable, tool] + list(args),
                                   cwd=self.directory,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stdout, stderr = process.communicate()
        return process.returncode, stdout, stderr

    def assert_invalid_modes(self, *modes):
        rc, _, stderr = self.run_cli(*(list(modes) + [self.archive]))
        with open(self.archive, 'rb') as fh:
            unchanged = fh.read() == self.original
        self.assertEqual((rc != 0, unchanged), (True, True))
        self.assertIn(b'error:', stderr.lower())

    def test_create_and_list(self):
        self.assert_invalid_modes('--create', '--list')

    def test_create_and_extract(self):
        self.assert_invalid_modes('--create', '--extract')

    def test_create_and_settypes(self):
        self.assert_invalid_modes('--create', '--settypes')

    def test_extract_and_list(self):
        self.assert_invalid_modes('--extract', '--list')

    def test_extract_and_settypes(self):
        self.assert_invalid_modes('--extract', '--settypes')

    def test_list_and_settypes(self):
        self.assert_invalid_modes('--list', '--settypes')

    def test_create_without_content(self):
        self.assert_invalid_modes('--create')

    def test_create_without_content_does_not_create_archive(self):
        archive = os.path.join(self.directory, 'new.zip')
        rc, _, stderr = self.run_cli('--create', archive)
        self.assertEqual((rc != 0, os.path.exists(archive)), (True, False))
        self.assertIn(b'error:', stderr.lower())

    def test_conflicting_short_options_with_content(self):
        with open(os.path.join(self.directory, 'newfile'), 'wb') as fh:
            fh.write(b'new content')
        rc, _, stderr = self.run_cli('-l', '-c', self.archive, 'newfile')
        with open(self.archive, 'rb') as fh:
            unchanged = fh.read() == self.original
        self.assertEqual((rc != 0, unchanged), (True, True))
        self.assertIn(b'error:', stderr.lower())

    def test_failed_create_preserves_archive(self):
        with open(os.path.join(self.directory, 'newfile'), 'wb') as fh:
            fh.write(b'new content')
        rc, _, stderr = self.run_cli('--create', self.archive, 'newfile', 'missing')
        self.assertEqual(rc, 1)
        self.assertIn(b'Cannot add', stderr)
        with open(self.archive, 'rb') as fh:
            self.assertEqual(fh.read(), self.original)
        self.assertEqual(sorted(os.listdir(self.directory)), ['archive.zip', 'newfile'])

    def test_failed_create_leaves_no_archive(self):
        rc, _, stderr = self.run_cli('--create', 'new.zip', 'missing')
        self.assertEqual(rc, 1)
        self.assertIn(b'Cannot add', stderr)
        self.assertEqual(os.listdir(self.directory), ['archive.zip'])

    def test_create_inside_input_directory(self):
        os.mkdir(os.path.join(self.directory, 'files'))
        archive = os.path.join(self.directory, 'files', 'out.zip')
        os.rename(self.archive, archive)
        rc, _, stderr = self.run_cli('--create', archive, 'files')
        self.assertEqual(rc, 0, stderr)
        with zipfile.ZipFile(archive, 'r') as zh:
            self.assertEqual(zh.namelist(), ['files/'])

    @unittest.skipIf(sys.version_info.major == 2, "The Python 2 zipfile module cannot write to a pipe")
    def test_create_to_pipe(self):
        with open(os.path.join(self.directory, 'newfile'), 'wb') as fh:
            fh.write(b'new content')
        rc, stdout, stderr = self.run_cli('--create', '/dev/stdout', 'newfile')
        self.assertEqual(rc, 0, stderr)
        with zipfile.ZipFile(io.BytesIO(stdout), 'r') as zh:
            self.assertEqual(zh.read(zh.namelist()[0]), b'new content')

    def test_create_over_directory(self):
        os.mkdir(os.path.join(self.directory, 'files'))
        rc, _, stderr = self.run_cli('--create', 'files', self.archive)
        self.assertEqual(rc, 1)
        self.assertIn(b'Cannot overwrite', stderr)

    def test_create_with_content(self):
        with open(os.path.join(self.directory, 'newfile'), 'wb') as fh:
            fh.write(b'new content')
        rc, _, stderr = self.run_cli('--create', self.archive, 'newfile')
        self.assertEqual(rc, 0, stderr)
        with zipfile.ZipFile(self.archive, 'r') as zh:
            self.assertEqual(len(zh.namelist()), 1)
            self.assertEqual(zh.read(zh.namelist()[0]), b'new content')

    def test_list_and_settypes_as_single_modes(self):
        for mode in ('--list', '--settypes'):
            rc, stdout, stderr = self.run_cli(mode, self.archive)
            self.assertEqual(rc, 0, stderr)
            self.assertIn(b'payload', stdout)
        with open(self.archive, 'rb') as fh:
            self.assertEqual(fh.read(), self.original)

    def test_extract_keeps_relative_member_inside_destination(self):
        archive = os.path.join(self.directory, 'relative.zip')
        with zipfile.ZipFile(archive, 'w') as zh:
            zh.writestr('a/../../up.txt', b'hello\n')
        destination = os.path.join(self.directory, 'out')
        rc, _, stderr = self.run_cli('--extract', '--chdir', destination, archive)
        self.assertEqual(rc, 0, stderr)
        extracted = os.path.join(destination, 'up.txt,fff')
        self.assertTrue(os.path.isfile(extracted))
        with open(extracted, 'rb') as fh:
            self.assertEqual(fh.read(), b'hello\n')
        self.assertFalse(os.path.exists(os.path.join(self.directory, 'up.txt,fff')))

    def test_extract_refuses_to_follow_link_out_of_destination(self):
        archive = os.path.join(self.directory, 'link.zip')
        with zipfile.ZipFile(archive, 'w') as zh:
            zh.writestr('link/payload', b'escaped')
        outside = os.path.join(self.directory, 'outside')
        destination = os.path.join(self.directory, 'out')
        os.mkdir(outside)
        os.mkdir(destination)
        os.symlink(outside, os.path.join(destination, 'link'))
        rc, _, stderr = self.run_cli('--extract', '--chdir', destination, archive)
        self.assertEqual(rc, 1)
        self.assertIn(b'Failed: Zip error: Refusing to extract', stderr)
        self.assertNotIn(b'Traceback', stderr)
        self.assertEqual(os.listdir(outside), [])

    def test_extract_as_single_mode(self):
        destination = os.path.join(self.directory, 'extracted')
        rc, _, stderr = self.run_cli('--extract', '--chdir', destination, self.archive)
        self.assertEqual(rc, 0, stderr)
        contents = []
        for root, _, files in os.walk(destination):
            for filename in files:
                with open(os.path.join(root, filename), 'rb') as fh:
                    contents.append(fh.read())
        self.assertEqual(contents, [b'keep this content'])
        with open(self.archive, 'rb') as fh:
            self.assertEqual(fh.read(), self.original)

    def extracted_files(self, archive, *members):
        """
        Extract members by name, and return the exit code, stderr and the files made.
        """
        destination = os.path.join(self.directory, 'extracted')
        rc, _, stderr = self.run_cli('--extract', '--chdir', destination, archive, *members)
        files = []
        for root, _, names in os.walk(destination):
            files.extend(os.path.relpath(os.path.join(root, name), destination) for name in names)
        return rc, stderr, sorted(files)

    def test_extract_by_name(self):
        archive = os.path.join(self.directory, 'names.zip')
        with zipfile.ZipFile(archive, 'w') as zh:
            for name in ('one', 'dir/two.txt', 'dir/three'):
                zh.writestr(name, name.encode('ascii'))

        # Names are in RISC OS format
        rc, stderr, files = self.extracted_files(archive, 'one', 'dir.two/txt')
        self.assertEqual(rc, 0, stderr)
        self.assertEqual(files, ['dir/two.txt,fff', 'one'])

    def test_extract_by_name_not_present(self):
        for name in ('missing', u'\u20ac'.encode('utf-8') if sys.version_info.major == 2 else u'\u20ac'):
            rc, stderr, files = self.extracted_files(self.archive, name)
            self.assertEqual((rc, files), (1, []), stderr)
            self.assertIn(b'is not in the archive', stderr)
            self.assertNotIn(b'Traceback', stderr)

    def test_no_mode_still_rejected(self):
        rc, _, stderr = self.run_cli(self.archive)
        self.assertNotEqual(rc, 0)
        self.assertIn(b'No action specified', stderr)
        with open(self.archive, 'rb') as fh:
            self.assertEqual(fh.read(), self.original)


class TestMemberNames(unittest.TestCase):
    """
    Looking up members by name, which may be unicode or in the RISC OS encoding.
    """

    def setUp(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as zh:
            zh.writestr('dir/cafe.txt', b'plain')
        self.zh = rozipfile.RISCOSZipFile(archive, 'r')
        self.addCleanup(self.zh.close)

    def test_lookup(self):
        for name in (b'dir.cafe/txt', u'dir.cafe/txt'):
            self.assertEqual(self.zh.getinfo(name).riscos_filename, b'dir.cafe/txt')
            self.assertEqual(self.zh.read(name), b'plain')

    def test_lookup_not_present(self):
        for name in (b'missing', u'missing', u'\u20ac'):
            self.assertRaises(KeyError, self.zh.getinfo, name)


class TestInsideDirectory(unittest.TestCase):
    """
    The check that a file to be extracted is inside the destination.
    """

    def test_inside(self):
        for filename, directory in (('/dir/file', '/dir'),
                                    ('/dir/sub/file', '/dir'),
                                    ('/dir', '/dir'),
                                    ('/file', '/'),
                                    ('/', '/'),
                                    ('file', '.')):
            self.assertTrue(rozipfile.is_inside_directory(filename, directory), (filename, directory))

    def test_outside(self):
        for filename, directory in (('/file', '/dir'),
                                    ('/directory/file', '/dir'),
                                    ('/dir/../file', '/dir'),
                                    ('../file', '.')):
            self.assertFalse(rozipfile.is_inside_directory(filename, directory), (filename, directory))


if __name__ == '__main__':
    unittest.main()
