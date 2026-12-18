# !/usr/bin/env python
"""Test Submission."""
import os
import shutil
import string
from unittest import TestCase, skipUnless
import tarfile
from hepdata_lib import Submission, Table, Variable, Uncertainty
from .test_utilities import tmp_directory_name

class TestSubmission(TestCase):
    """Test the Submission class."""
    def test_add_table_typechecks(self):
        """Test the type checks in the add_table function."""

        # Verify that the type check works
        test_submission = Submission()
        test_table = Table("Some Table")
        test_variable = Variable("Some Variable")
        test_uncertainty = Uncertainty("Some Uncertainty")
        try:
            test_submission.add_table(test_table)
        except TypeError:
            self.fail("Submission.add_table raised an unexpected TypeError.")

        with self.assertRaises(TypeError):
            test_submission.add_table(5)
        with self.assertRaises(TypeError):
            test_submission.add_table([1, 3, 5])
        with self.assertRaises(TypeError):
            test_submission.add_table("a string")
        with self.assertRaises(TypeError):
            test_submission.add_table(test_variable)
        with self.assertRaises(TypeError):
            test_submission.add_table(test_uncertainty)

    def test_additional_resource_size(self):
        """Test the file checks in the add_additional_variable function."""

        testpath = "./testfile.dat"
        test_submission = Submission()
        self.addCleanup(os.remove, testpath)

        # Check with non-existent file
        with self.assertRaises(RuntimeError):
            test_submission.add_additional_resource("Some description", testpath, copy_file=True)

        # Check with file that is too big
        size = int(2e8) # bytes in 200 MB
        with open(testpath, "wb") as testfile:
            testfile.write(bytes("\0" * size, "utf-8"))
        with self.assertRaises(RuntimeError):
            test_submission.add_additional_resource("Some description", testpath, copy_file=True)

        # Clean up
        os.remove(testpath)

        # Check with file that is not too big.
        size = int(5e7) # bytes in 50 MB
        with open(testpath, "wb") as testfile:
            testfile.write(bytes("\0" * size, "utf-8"))
        try:
            test_submission.add_additional_resource("Some description", testpath,
                                                    copy_file=True, file_type="HistFactory")
        except RuntimeError:
            self.fail("Submission.add_additional_resource raised an unexpected RuntimeError.")

        # Clean up
        self.doCleanups()

    def test_create_files(self):
        """Test create_files() for Submission."""

        # Set test directory/file pat
        testdir = tmp_directory_name()
        testpath = "./testfile.txt"

        with open(testpath, "a", encoding="utf-8") as f:
            f.close()

        self.addCleanup(os.remove, testpath)

        # Create submission and set values for testing
        test_submission = Submission()
        test_submission.add_record_id(1657397, "inspire")
        test_submission.add_related_recid(111)
        test_submission.add_additional_resource("Some description", testpath,
                                                copy_file=True, file_type="HistFactory")
        # Create table and set test values
        test_table = Table("test")
        test_table.add_related_doi("10.17182/hepdata.1.v1/t1")
        test_submission.add_table(test_table)

        test_submission.create_files(testdir)

        self.doCleanups()

    def test_create_files_same_name_different_folders(self):
        """Files with the same name from different folders would overwrite each other."""
        testdir = tmp_directory_name()
        folder = tmp_directory_name()
        for channel in ["ee", "mumu"]:
            os.makedirs(os.path.join(folder, channel))
            for name in ["limit.pdf", "data.root"]:
                with open(os.path.join(folder, channel, name), "w", encoding="utf-8") as f:
                    f.write(channel)
        self.addCleanup(shutil.rmtree, folder)

        # Images: both would become limit.png
        sub = Submission()
        for channel in ["ee", "mumu"]:
            table = Table(f"Limits {channel}")
            table.add_image(os.path.join(folder, channel, "limit.pdf"))
            sub.add_table(table)
        with self.assertRaisesRegex(ValueError, "limit.png"):
            sub.create_files(testdir)
        self.assertFalse(os.path.exists(testdir))

        # Additional resources: both would be copied to data.root
        sub = Submission()
        for channel in ["ee", "mumu"]:
            table = Table(f"Limits {channel}")
            table.add_additional_resource("ROOT file", os.path.join(folder, channel, "data.root"),
                                          copy_file=True)
            sub.add_table(table)
        with self.assertRaisesRegex(ValueError, "data.root"):
            sub.create_files(testdir)

        # The same file in several tables is fine
        sub = Submission()
        for channel in ["ee", "mumu"]:
            table = Table(f"Limits {channel}")
            table.add_additional_resource("ROOT file", os.path.join(folder, "ee", "data.root"),
                                          copy_file=True)
            sub.add_table(table)
        sub.create_files(testdir)
        self.addCleanup(shutil.rmtree, testdir)
        self.assertTrue(os.path.isfile(os.path.join(testdir, "data.root")))

    def test_create_files_clash_with_yaml_files(self):
        """Resources and tables must not take the name of a YAML file written by create_files."""
        testdir = tmp_directory_name()
        folder = tmp_directory_name()
        os.makedirs(folder)
        self.addCleanup(shutil.rmtree, folder)
        for name in ["submission.yaml", "limits_ee.yaml"]:
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write("not the real file")

        # A resource called submission.yaml
        sub = Submission()
        sub.add_table(Table("Limits ee"))
        sub.add_additional_resource("Notes", os.path.join(folder, "submission.yaml"),
                                    copy_file=True)
        with self.assertRaisesRegex(ValueError, "submission.yaml"):
            sub.create_files(testdir)

        # A resource with the name of a table's YAML file
        sub = Submission()
        table = Table("Limits ee")
        table.add_additional_resource("Notes", os.path.join(folder, "limits_ee.yaml"),
                                      copy_file=True)
        sub.add_table(table)
        with self.assertRaisesRegex(ValueError, "limits_ee.yaml"):
            sub.create_files(testdir)

        # Two tables that get the same YAML file
        sub = Submission()
        sub.add_table(Table("Limits ee"))
        sub.add_table(Table("limits ee"))
        with self.assertRaisesRegex(ValueError, "limits_ee.yaml"):
            sub.create_files(testdir)
        self.assertFalse(os.path.exists(testdir))

    def test_create_files_image_and_thumbnail_clash(self):
        """The full-size image of one file must not overwrite the thumbnail of another."""
        folder = tmp_directory_name()
        os.makedirs(folder)
        self.addCleanup(shutil.rmtree, folder)
        with open(os.path.join(folder, "plot.pdf"), "w", encoding="utf-8") as f:
            f.write("plot")
        try:
            os.symlink("plot.pdf", os.path.join(folder, "thumb_plot.pdf"))
        except OSError:
            self.skipTest("cannot make symbolic links here")
        if not os.path.isfile(os.path.join(folder, "thumb_plot.pdf")):
            self.skipTest("symbolic links do not work here")

        # thumb_plot.pdf is the same file as plot.pdf, but its image is thumb_plot.png,
        # which is also the thumbnail of plot.pdf
        sub = Submission()
        table = Table("Plots")
        table.add_image(os.path.join(folder, "plot.pdf"))
        table.add_image(os.path.join(folder, "thumb_plot.pdf"))
        sub.add_table(table)
        with self.assertRaisesRegex(ValueError, "thumb_plot.png"):
            sub.check_output_names()

    @skipUnless(os.path.normcase("A") == "a", "file names are case-sensitive here")
    def test_create_files_names_differ_in_case(self):
        """Where file names ignore case, Limit.png and limit.png are the same file."""
        folder = tmp_directory_name()
        self.addCleanup(shutil.rmtree, folder)
        for channel, name in [("ee", "Limit.pdf"), ("mumu", "limit.pdf")]:
            os.makedirs(os.path.join(folder, channel))
            with open(os.path.join(folder, channel, name), "w", encoding="utf-8") as f:
                f.write(channel)

        sub = Submission()
        for channel, name in [("ee", "Limit.pdf"), ("mumu", "limit.pdf")]:
            table = Table(f"Limits {channel}")
            table.add_image(os.path.join(folder, channel, name))
            sub.add_table(table)
        with self.assertRaisesRegex(ValueError, "(?i)limit.png"):
            sub.check_output_names()

    def test_create_files_with_removal(self):
        """Test the removal of old files in create_files()"""
        testdir = tmp_directory_name()

        # Step 1: Create test directory containing random file
        os.makedirs(testdir)
        self.addCleanup(shutil.rmtree, testdir)
        testfile = os.path.join(testdir, "test.txt")
        with open(testfile, "w", encoding="utf-8") as f:
            f.write("test")
        self.assertTrue(os.path.isfile(testfile))

        # Step 2: Create submission and write output to test directory
        # Without overwriting of files
        test_submission = Submission()
        tab = Table("test")
        test_submission.add_table(tab)
        test_submission.create_files(testdir, remove_old=False)

        # Test file should still exist
        self.assertTrue(os.path.isfile(testfile))

        # Step 3: Recreate submission files with removal
        test_submission.create_files(testdir, remove_old=True)

        # Test file should no longer exist
        self.assertFalse(os.path.isfile(testfile))


    def test_read_abstract(self):
        """Test read_abstract function."""
        some_string = string.ascii_lowercase

        testfile = "testfile.txt"
        self.addCleanup(os.remove, testfile)

        with open(testfile, "w", encoding="utf-8") as f:
            f.write(some_string)

        test_submission = Submission()
        test_submission.read_abstract(testfile)

        self.assertEqual(test_submission.comment, some_string)

        self.doCleanups()

    def test_read_abstract_newlines(self):
        """Test that read_abstract preserves newlines by default and strips when requested."""
        multiline_text = "First line of abstract\nsecond line.\n\nSecond paragraph."
        crlf_text = "First line\r\nsecond line."

        testfile = "testfile_newlines.txt"
        self.addCleanup(os.remove, testfile)

        with open(testfile, "w", encoding="utf-8", newline="") as file_handle:
            file_handle.write(multiline_text)

        test_submission = Submission()
        test_submission.read_abstract(testfile)
        self.assertEqual(test_submission.comment, multiline_text)

        test_submission.read_abstract(testfile, strip_newlines=True)
        self.assertEqual(
            test_submission.comment,
            "First line of abstractsecond line.Second paragraph."
        )

        with open(testfile, "w", encoding="utf-8", newline="") as file_handle:
            file_handle.write(crlf_text)

        test_submission.read_abstract(testfile)
        self.assertEqual(test_submission.comment, "First line\nsecond line.")

        self.doCleanups()

    def test_nested_files_to_copy(self):
        """Test that file copying works when tables have files."""
        # Create random test file
        testfile = "testfile.txt"
        with open(testfile, "w", encoding="utf-8") as f:
            f.write("test")
        self.addCleanup(os.remove, testfile)

        # Output files
        testdirectory = "./testout"
        self.addCleanup(shutil.rmtree, testdirectory)
        self.addCleanup(os.remove, "submission.tar.gz")

        # Add resource to table, add table to Submission
        sub = Submission()
        tab = Table('test')
        tab.add_additional_resource("a_resource",testfile, copy_file=True)
        sub.add_table(tab)

        # Write outputs
        sub.create_files(testdirectory)

        # Check that test file is actually in the tar ball
        with tarfile.open("submission.tar.gz", "r:gz") as tar:
            try:
                tar.getmember(testfile)
            except KeyError:
                self.fail("Submission.create_files failed to write all files to tar ball.")

    def test_add_related_doi(self):
        """Test insertion and retrieval of recid values in the Table object"""
        # Possibly unnecessary boundary testing
        test_data = [
            {"doi": "10.17182/hepdata.1.v1/t1", "error": False},
            {"doi": "10.17182/hepdata.1", "error": ValueError},
            {"doi": "10.17182/hepdata.1.v1", "error": ValueError},
            {"doi": "10.17182/hepdata.1.v1/a2", "error": ValueError},
            {"doi": "not_valid", "error": ValueError},
            {"doi": 1, "error": TypeError},
        ]
        table = Table("Table")
        for test in test_data:
            if test["error"]:
                self.assertRaises(test["error"], table.add_related_doi, test["doi"])
            else:
                table.add_related_doi(test["doi"])
                assert test["doi"] == table.related_tables[-1]
        assert len(table.related_tables) == 1

    def test_add_related_recid(self):
        """Test insertion and retrieval of recid values in the Submission object"""
        test_data = [
            {"recid": 1, "error": False},
            {"recid": "1", "error": False},
            {"recid": -1, "error": ValueError},
            {"recid": "a", "error": TypeError}
        ]
        sub = Submission()
        for test in test_data:
            if test["error"]:
                self.assertRaises(test["error"], sub.add_related_recid, test["recid"])
            else:
                sub.add_related_recid(test["recid"])
                assert int(test["recid"]) == sub.related_records[-1]
        assert len(sub.related_records) == 2

    def test_add_data_license(self):
        """Test addition of data license entries to the Table class"""
        test_data = [
            {"expected_err": None, "data_license": ["name", "url", "desc"]},  # Valid, full
            {"expected_err": None, "data_license": ["name", "url", None]},  # Valid, no desc
            {"expected_err": ValueError, "data_license": ["name", None, "desc"]},  # Error, no url
            {"expected_err": ValueError, "data_license": [None, "url", "desc"]}  # Error, no name
        ]
        tab = Table("Table")  # Test table class
        for test in test_data:
            # Check if an error is expected here or not
            if test["expected_err"]:
                self.assertRaises(test["expected_err"], tab.add_data_license, *test["data_license"])
            else:
                # Check data exists and is correct
                tab.add_data_license(*test["data_license"])
                assert tab.data_license["name"] == test["data_license"][0]
                assert tab.data_license["url"] == test["data_license"][1]
